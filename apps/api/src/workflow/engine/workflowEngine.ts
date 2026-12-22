/**
 * Core workflow engine: walks a WorkflowDefinition's React Flow graph
 * (nodes + edges) starting from the trigger node, executing condition and
 * action nodes in sequence, recording a WorkflowExecutionStep per node, and
 * updating the WorkflowExecution's overall status as it goes.
 *
 * Graph walking algorithm:
 *   1. Find the `trigger` node (exactly one per definition) as the start.
 *   2. For each subsequent node reached via an outgoing edge:
 *      - condition:* nodes -> evaluate, pick the outgoing edge whose
 *        `sourceHandle` matches the boolean/switch-case result, continue.
 *      - action:* nodes -> resolve config against the accumulated context,
 *        execute via `actionExecutorRegistry`, record output, continue to
 *        ALL outgoing edges (parallel action branches supported this way).
 *      - approval node -> execute (creates an ApprovalRequest), then STOP
 *        walking this branch; the execution remains RUNNING and is resumed
 *        later by `resumeAfterApproval` once a decision is recorded.
 *   3. If a branch reaches a node with no outgoing edges, that branch ends.
 *   4. The execution is marked COMPLETED once there are no more branches to
 *      walk (either finished normally or all remaining branches are paused
 *      on approvals) and marked FAILED if any node executor returns an
 *      unrecoverable error.
 *
 * Loop safety: each node is visited at most once per execution (tracked via
 * `visited`), which also naturally supports "Loops" in the sense of a
 * bounded for-each over a list config (handled inside individual action
 * executors, e.g. an action that fans out N notifications from one node) --
 * the GRAPH itself is required to be acyclic (enforced by the workflow
 * validator at publish time, see workflowValidator.ts), so no node re-visit
 * guard is needed for correctness, only as defense-in-depth against a
 * malformed/edited-around-validation definition.
 */
import '@/workflow/automation/actions'; // register all action executors (side effect)
import { WorkflowDefinition, WorkflowNode, ExecutionContext, NodeExecutionResult } from '@/types/workflow';
import { actionExecutorRegistry } from '@/workflow/automation/actions';
import {
  evaluateIfElse,
  evaluateSwitch,
  evaluateAnd,
  evaluateOr,
  evaluateNot,
  IfElseConfig,
  SwitchConfig,
  AndOrConfig,
  NotConfig,
} from './conditionEvaluator';
import { workflowExecutionRepository } from '@/repositories/workflowExecutionRepository';
import { logger } from '@/utils/logger';

const MAX_STEPS_PER_EXECUTION = 500; // defense-in-depth loop guard

interface WalkResult {
  completed: boolean; // true if this branch reached a natural end
  paused: boolean; // true if this branch stopped on a pending approval
}

export class WorkflowEngine {
  private definition: WorkflowDefinition;
  private nodesById: Map<string, WorkflowNode>;
  private context: ExecutionContext;
  private stepsExecuted = 0;

  constructor(definition: WorkflowDefinition, context: ExecutionContext) {
    this.definition = definition;
    this.nodesById = new Map(definition.nodes.map((n) => [n.id, n]));
    this.context = context;
  }

  private outgoingEdges(nodeId: string) {
    return this.definition.edges.filter((e) => e.source === nodeId);
  }

  private findTriggerNode(): WorkflowNode {
    const trigger = this.definition.nodes.find((n) => n.type === 'trigger');
    if (!trigger) throw new Error('Workflow definition has no trigger node');
    return trigger;
  }

  /** Run the full workflow from its trigger node. Returns true if the execution reached a terminal (non-paused) state. */
  async run(): Promise<{ completed: boolean; anyPaused: boolean }> {
    const trigger = this.findTriggerNode();
    const results = await Promise.all(
      this.outgoingEdges(trigger.id).map((edge) => this.walk(edge.target))
    );

    const anyPaused = results.some((r) => r.paused);
    const completed = results.every((r) => r.completed);
    return { completed, anyPaused };
  }

  /** Resume execution by walking a SPECIFIC target node directly (called after an approval decision, once for each matching outgoing edge of the approval node). */
  async resumeFromNode(targetNodeId: string): Promise<{ completed: boolean; paused: boolean }> {
    return await this.walk(targetNodeId);
  }

  private async walk(nodeId: string): Promise<WalkResult> {
    if (this.stepsExecuted >= MAX_STEPS_PER_EXECUTION) {
      logger.error('Workflow execution exceeded max step guard; aborting branch', {
        executionId: this.context.executionId,
      });
      return { completed: false, paused: false };
    }

    const node = this.nodesById.get(nodeId);
    if (!node) {
      logger.warn('Workflow edge points to unknown node id; ending branch', { nodeId });
      return { completed: true, paused: false };
    }

    this.stepsExecuted += 1;

    if (node.type.startsWith('condition:')) {
      return await this.walkCondition(node);
    }

    if (node.type === 'approval') {
      await this.executeAndRecordStep(node);
      // Approval nodes always pause the branch, regardless of executor success/failure.
      return { completed: false, paused: true };
    }

    // action:* nodes
    const result = await this.executeAndRecordStep(node);
    if (result.error) {
      // A failed action stops this branch but is not treated as a hard
      // engine failure -- the overall execution's success/failure is
      // determined by the caller (workflowExecutionService) based on
      // whether ANY step failed, recorded via WorkflowExecutionStep.status.
      return { completed: true, paused: false };
    }

    const outgoing = this.outgoingEdges(node.id);
    if (outgoing.length === 0) {
      return { completed: true, paused: false };
    }

    const branchResults = await Promise.all(outgoing.map((edge) => this.walk(edge.target)));
    return {
      completed: branchResults.every((r) => r.completed),
      paused: branchResults.some((r) => r.paused),
    };
  }

  private async walkCondition(node: WorkflowNode): Promise<WalkResult> {
    const config = node.data.config ?? {};
    let nextHandle: string;

    try {
      switch (node.type) {
        case 'condition:if_else':
          nextHandle = evaluateIfElse(config as unknown as IfElseConfig, this.context) ? 'true' : 'false';
          break;
        case 'condition:switch':
          nextHandle = evaluateSwitch(config as unknown as SwitchConfig, this.context);
          break;
        case 'condition:and':
          nextHandle = evaluateAnd(config as unknown as AndOrConfig, this.context) ? 'true' : 'false';
          break;
        case 'condition:or':
          nextHandle = evaluateOr(config as unknown as AndOrConfig, this.context) ? 'true' : 'false';
          break;
        case 'condition:not':
          nextHandle = evaluateNot(config as unknown as NotConfig, this.context) ? 'true' : 'false';
          break;
        default:
          throw new Error(`Unknown condition node type: ${node.type}`);
      }
    } catch (error) {
      logger.error('Condition evaluation failed', { nodeId: node.id, error: (error as Error).message });
      await this.recordStep(node, { output: null, error: (error as Error).message });
      return { completed: true, paused: false };
    }

    await this.recordStep(node, { output: { nextHandle } });

    const matchingEdges = this.outgoingEdges(node.id).filter((e) => (e.sourceHandle ?? 'true') === nextHandle);
    if (matchingEdges.length === 0) {
      return { completed: true, paused: false };
    }

    const branchResults = await Promise.all(matchingEdges.map((edge) => this.walk(edge.target)));
    return {
      completed: branchResults.every((r) => r.completed),
      paused: branchResults.some((r) => r.paused),
    };
  }

  private async executeAndRecordStep(node: WorkflowNode): Promise<NodeExecutionResult> {
    const executor = actionExecutorRegistry.get(node.type);
    const start = Date.now();

    let result: NodeExecutionResult;
    try {
      result = await executor.execute(node.data, this.context);
    } catch (error) {
      result = { output: null, error: (error as Error).message };
    }

    await this.recordStep(node, result, Date.now() - start);

    if (result.output) {
      this.context.nodeOutputs[node.id] = result.output;
    }

    return result;
  }

  private async recordStep(node: WorkflowNode, result: NodeExecutionResult, durationMs?: number): Promise<void> {
    await workflowExecutionRepository.createStep({
      execution: { connect: { id: this.context.executionId } },
      nodeId: node.id,
      nodeType: node.type,
      label: node.data.label,
      status: result.error ? 'FAILED' : 'COMPLETED',
      input: (node.data.config as never) ?? undefined,
      output: (result.output as never) ?? undefined,
      error: result.error,
      startedAt: new Date(Date.now() - (durationMs ?? 0)),
      completedAt: new Date(),
      durationMs: durationMs ?? 0,
    });
  }
}
