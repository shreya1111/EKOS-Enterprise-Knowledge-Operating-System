"""create agent tables for multi-agent system

Revision ID: 1d79a945602e
Revises: e1efcdea9bdf
Create Date: 2026-07-16 00:26:54.310714

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '1d79a945602e'
down_revision: Union[str, None] = 'e1efcdea9bdf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create ai_agent_sessions table
    op.create_table('ai_agent_sessions',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('user_id', sa.String(36), nullable=False),
        sa.Column('title', sa.String(512), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True, server_default=sa.text('true')),
        sa.Column('message_count', sa.Integer(), nullable=True, server_default=sa.text('0')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ai_agent_sessions_organization_id_idx', 'organization_id'),
        sa.Index('ai_agent_sessions_user_id_idx', 'user_id'),
        comment='Multi-agent conversation sessions (Phase 4)'
    )

    # Create ai_agent_messages table
    op.create_table('ai_agent_messages',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('session_id', sa.String(36), nullable=False),
        sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('role', sa.String(16), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('plan', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('agent_outputs', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('tool_calls', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('citations', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('compliance_flags', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('reviewer_feedback', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('model_used', sa.String(128), nullable=True),
        sa.Column('provider_used', sa.String(64), nullable=True),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['ai_agent_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ai_agent_messages_session_id_idx', 'session_id'),
        sa.Index('ai_agent_messages_organization_id_idx', 'organization_id')
    )

    # Create ai_agent_execution_traces table
    op.create_table('ai_agent_execution_traces',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('session_id', sa.String(36), nullable=False),
        sa.Column('message_id', sa.String(36), nullable=False),
        sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('node_name', sa.String(64), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('input_summary', sa.Text(), nullable=True),
        sa.Column('output_summary', sa.Text(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('retry_attempt', sa.Integer(), nullable=True, server_default=sa.text('0')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ai_agent_execution_traces_session_id_idx', 'session_id'),
        sa.Index('ai_agent_execution_traces_message_id_idx', 'message_id'),
        sa.Index('ai_agent_execution_traces_organization_id_idx', 'organization_id'),
        sa.Index('ai_agent_execution_traces_created_at_idx', 'created_at')
    )


def downgrade() -> None:
    op.drop_table('ai_agent_execution_traces')
    op.drop_table('ai_agent_messages')
    op.drop_table('ai_agent_sessions')
