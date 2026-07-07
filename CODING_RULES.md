# Enterprise Knowledge Operating System
# Coding Rules

Version: 1.0

---

# Objective

This project must be implemented as production-grade enterprise software.

Every implementation must prioritize:

- Scalability
- Maintainability
- Security
- Performance
- Readability
- Testability

Never optimize for writing less code.

Always optimize for writing better software.

---

# General Rules

Always generate complete implementations.

Never leave TODOs.

Never create placeholders.

Never generate pseudo code.

Every feature must compile.

Never break previous functionality.

---

# Architecture

Follow Clean Architecture.

Routes

↓

Controllers

↓

Services

↓

Repositories

↓

Database

Controllers must never contain business logic.

Repositories must never contain business logic.

Services own all business logic.

---

# SOLID Principles

Always follow

- Single Responsibility
- Open Closed
- Liskov Substitution
- Interface Segregation
- Dependency Inversion

---

# Code Quality

Never duplicate code.

Prefer reusable utilities.

Prefer composition over inheritance.

Avoid long methods.

Avoid large classes.

Keep functions focused.

---

# Naming Convention

Folders

lowercase

Files

kebab-case

Components

PascalCase

Functions

camelCase

Variables

camelCase

Interfaces

PascalCase

Enums

PascalCase

Constants

UPPER_CASE

---

# Typescript Rules

Strict mode.

Never use any.

Use interfaces.

Use generics when appropriate.

Use readonly whenever possible.

Strong typing everywhere.

---

# API Rules

RESTful APIs only.

Standard Response

Success

{
  "success": true,
  "message": "",
  "data": {}
}

Failure

{
  "success": false,
  "error": "",
  "code": ""
}

Never expose stack traces.

---

# Error Handling

Use global error handlers.

Create custom exceptions.

Return meaningful messages.

Never silently ignore errors.

---

# Validation

Validate every request.

Validate every response.

Validate environment variables.

Never trust client input.

Use Zod.

---

# Security

Never hardcode

Passwords

API Keys

Secrets

JWT Secrets

URLs

Always use .env

Use Helmet

Use CORS

Use Rate Limiting

Use bcrypt

Use JWT

Use HTTP Only Cookies

---

# Database

UUID primary keys.

Indexes.

Foreign keys.

Soft deletes.

Transactions.

Migration driven.

Never write raw SQL unless required.

---

# Logging

Never use console.log.

Use structured logging.

Log

Requests

Errors

Warnings

AI calls

Workflow execution

---

# Performance

Use pagination.

Lazy loading.

Caching.

Async processing.

Streaming when applicable.

---

# Frontend

Reusable components.

Reusable hooks.

Reusable services.

Responsive.

Accessible.

Minimal.

Enterprise UI.

---

# React

Functional Components only.

Hooks only.

No class components.

Keep components small.

---

# State Management

Zustand

↓

Client State

TanStack Query

↓

Server State

Never mix them.

---

# AI Modules

Provider independent.

Never hardcode model providers.

Support configuration-based providers.

Every AI service must expose an interface.

---

# Testing

Every module requires

Unit Tests

Integration Tests

Mock Services

No untested business logic.

---

# Documentation

Every module must include

README

Architecture Notes

Configuration

Examples

---

# Pull Request Rules

Never modify unrelated files.

Never refactor unless requested.

Keep changes atomic.

One feature per commit.

---

# AI Coding Rules

When generating code:

Always generate complete files.

Never omit imports.

Never omit exports.

Never assume existing code.

Preserve project architecture.

Do not rewrite completed phases.

Only modify files related to the requested task.

If a dependency is required, install it.

If configuration changes are required, update them.

If environment variables are required, document them.

If migrations are required, generate them.

If tests are required, generate them.

Always end with

- Files Created
- Files Modified
- APIs Added
- Database Changes
- Dependencies Added
- Testing Instructions