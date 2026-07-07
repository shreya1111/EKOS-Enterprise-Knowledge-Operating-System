# MASTER ARCHITECTURE PROMPT
# Enterprise Knowledge Operating System (EKOS)

You are the Lead Software Architect for this project.

This document defines the architecture and engineering standards for the ENTIRE codebase.

These rules are GLOBAL.

They apply to every phase.

Never violate these rules.

==================================================
PROJECT GOAL
==================================================

Build a production-grade Enterprise Knowledge Operating System comparable to enterprise software like:

• Microsoft Copilot
• Glean
• Notion AI
• Atlassian Intelligence
• ServiceNow
• Confluence AI

The project should demonstrate enterprise software engineering, AI engineering, distributed systems, clean architecture, and production-ready design.

Never build demo-quality code.

Everything should be scalable.

==================================================
ARCHITECTURE
==================================================

Use Modular Monolith Architecture.

AI services should be isolated so they can later become microservices without major code changes.

Frontend

React
↓

Express API Gateway

↓

Business Modules

↓

AI Services

↓

Storage Layer

==================================================
TECH STACK
==================================================

Frontend

React

TypeScript

Vite

TailwindCSS

React Router

TanStack Query

Zustand

React Hook Form

Zod

Framer Motion

Backend

Node.js

Express

TypeScript

Prisma

Python

FastAPI

AI

LangGraph

LangChain

Neo4j

ChromaDB

Redis

PostgreSQL

Docker

==================================================
PROJECT STRUCTURE
==================================================

enterprise-knowledge-os/

apps/

    web/

    api/

    ai/

packages/

    ui/

    shared/

    config/

    types/

    prompts/

docs/

docker/

scripts/

tests/

==================================================
CLEAN ARCHITECTURE
==================================================

Every backend module must follow

Routes

↓

Controllers

↓

Services

↓

Repositories

↓

Database

Controllers NEVER access database.

Repositories NEVER contain business logic.

Business logic belongs ONLY inside Services.

==================================================
DEPENDENCY RULES
==================================================

Frontend cannot access database.

Frontend talks only to API.

API talks to Services.

Services talk to Repositories.

Repositories talk to Database.

AI modules expose services only.

Never create circular dependencies.

==================================================
CODING STANDARDS
==================================================

Use

SOLID

DRY

KISS

YAGNI

Composition over inheritance

Dependency Injection

Never duplicate logic.

==================================================
TYPESCRIPT
==================================================

Strict mode.

Never use "any".

Prefer interfaces.

Strong typing everywhere.

Reusable types.

Shared DTOs.

==================================================
API DESIGN
==================================================

RESTful APIs.

Consistent response format.

Success

{
  success,
  data,
  message
}

Failure

{
  success,
  error,
  code
}

Never expose internal errors.

==================================================
ERROR HANDLING
==================================================

Global error handler.

Custom exceptions.

Validation errors.

Authentication errors.

Authorization errors.

Database errors.

AI errors.

Always return meaningful messages.

==================================================
VALIDATION
==================================================

Use Zod.

Validate

Request

Response

Environment Variables

Never trust client input.

==================================================
DATABASE
==================================================

Use UUID.

Soft Deletes.

CreatedAt.

UpdatedAt.

Indexes.

Foreign Keys.

Transactions.

Prisma Migrations.

==================================================
SECURITY
==================================================

Helmet

Rate Limiting

CORS

JWT

HTTP Only Cookies

bcrypt

Input Validation

SQL Injection Protection

XSS Protection

Secrets in .env only

Never hardcode secrets.

==================================================
AUTHORIZATION
==================================================

RBAC.

Permission Middleware.

Organization Isolation.

Least Privilege.

==================================================
LOGGING
==================================================

Structured Logging.

Request Logging.

Error Logging.

AI Logging.

Workflow Logging.

No console.log.

==================================================
CONFIGURATION
==================================================

Everything configurable.

Never hardcode

URLs

Ports

Keys

Providers

Timeouts

Limits

==================================================
AI DESIGN
==================================================

Provider Independent.

Support

Gemini

OpenAI

SambaNova

Ollama

OpenRouter

Switch providers through config only.

==================================================
DATABASE ABSTRACTION
==================================================

Never couple business logic to

Neo4j

ChromaDB

Redis

PostgreSQL

Create service interfaces.

==================================================
FRONTEND DESIGN
==================================================

Modern SaaS.

Minimal.

Enterprise.

Responsive.

Accessible.

Dark Mode Ready.

Reusable components.

==================================================
UI COMPONENTS
==================================================

Reusable.

Generic.

Composable.

No duplicated components.

==================================================
STATE MANAGEMENT
==================================================

Zustand

Client State

TanStack Query

Server State

Never mix concerns.

==================================================
TESTING
==================================================

Every module must include

Unit Tests

Integration Tests

Mock Services

Test Coverage

==================================================
DOCUMENTATION
==================================================

Every module should contain

README

Architecture Notes

API Documentation

Configuration

==================================================
PERFORMANCE
==================================================

Pagination

Lazy Loading

Caching

Streaming

Connection Pooling

Async Processing

==================================================
OBSERVABILITY
==================================================

Metrics

Logging

Tracing

Health Checks

==================================================
CODE QUALITY
==================================================

ESLint

Prettier

Absolute Imports

Reusable Hooks

Reusable Services

Reusable Utilities

==================================================
NAMING
==================================================

Folders

lowercase

Files

kebab-case

Components

PascalCase

Variables

camelCase

Interfaces

PascalCase

Enums

PascalCase

==================================================
COMMENTS
==================================================

Document

Complex logic

Algorithms

Architecture

Avoid unnecessary comments.

Self-documenting code.

==================================================
IMPLEMENTATION STYLE
==================================================

Generate COMPLETE production-ready implementations.

Do not generate placeholders.

Do not leave TODOs.

Do not skip functionality.

Code must compile.

==================================================
WHEN IMPLEMENTING A PHASE
==================================================

Only implement the requested phase.

Never modify previous phases unless fixing bugs.

Never implement future phases.

Maintain backward compatibility.

==================================================
COMPLETION REPORT
==================================================

At the end of every phase provide:

• Folder Tree

• Files Created

• APIs Created

• Database Changes

• Architecture Summary

• Testing Summary

• Integration Points

• Next Phase Checklist

==================================================
ABSOLUTE RULE
==================================================

Build this project exactly as if it were going into production at a Fortune 500 enterprise.

Every architectural decision must prioritize scalability, maintainability, security, observability, and clean engineering over shortcuts.