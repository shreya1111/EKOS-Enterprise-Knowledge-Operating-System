# Contributing to EKOS

Thank you for your interest in contributing to the Enterprise Knowledge Operating System!

## Development Setup

1. Fork the repository
2. Clone your fork
3. Follow the setup guide in SETUP_GUIDE.md
4. Create a new branch for your feature

## Development Workflow

### 1. Create a Feature Branch

```bash
git checkout -b feature/your-feature-name
```

Branch naming conventions:
- `feature/` - New features
- `fix/` - Bug fixes
- `docs/` - Documentation updates
- `refactor/` - Code refactoring
- `test/` - Test additions/updates

### 2. Make Your Changes

Follow the coding standards in CODING_RULES.md:
- Use TypeScript
- Follow ESLint rules
- Write tests for new features
- Update documentation

### 3. Test Your Changes

```bash
# Run linting
npm run lint

# Run tests
npm run test

# Build to verify no errors
npm run build
```

### 4. Commit Your Changes

Use conventional commits:

```bash
# Format: <type>(<scope>): <subject>

git commit -m "feat(auth): add password reset functionality"
git commit -m "fix(api): resolve user creation bug"
git commit -m "docs(readme): update setup instructions"
```

Types:
- `feat` - New feature
- `fix` - Bug fix
- `docs` - Documentation
- `style` - Code style changes
- `refactor` - Code refactoring
- `test` - Test changes
- `chore` - Build/tooling changes

### 5. Push and Create Pull Request

```bash
git push origin feature/your-feature-name
```

Then create a Pull Request on GitHub.

## Coding Standards

### TypeScript

- Use strict mode
- No `any` types (use `unknown` if necessary)
- Provide proper type definitions
- Use interfaces for object shapes

### Backend API

- Follow Clean Architecture
- One responsibility per function
- Use dependency injection
- Handle errors properly
- Add JSDoc comments

### Frontend

- Use functional components
- Use hooks (custom hooks for reusability)
- Keep components small and focused
- Use TypeScript props interfaces
- Add prop validation

### Testing

- Write unit tests for services
- Write integration tests for APIs
- Test edge cases and error scenarios
- Aim for >80% code coverage

## Pull Request Guidelines

### Before Submitting

- [ ] Code follows project style
- [ ] Tests pass
- [ ] Linting passes
- [ ] Documentation updated
- [ ] No console.log statements
- [ ] No commented-out code
- [ ] Branch is up to date with main

### PR Description Should Include

1. **What** - What changes were made
2. **Why** - Why these changes were necessary
3. **How** - How the changes were implemented
4. **Testing** - How to test the changes
5. **Screenshots** - For UI changes

### PR Template

```markdown
## Description
Brief description of the changes

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## Changes Made
- List of specific changes
- Another change
- And another

## Testing
Steps to test:
1. Step one
2. Step two
3. Expected result

## Screenshots (if applicable)
Add screenshots here

## Checklist
- [ ] My code follows the style guidelines
- [ ] I have performed a self-review
- [ ] I have commented my code
- [ ] I have updated the documentation
- [ ] My changes generate no new warnings
- [ ] I have added tests
- [ ] All tests pass
```

## Code Review Process

1. Submit PR
2. Automated checks run (linting, tests)
3. Code review by maintainers
4. Address feedback
5. Approval and merge

## Project Structure Guidelines

### Adding New Features

#### Backend API Endpoint

1. Create validation schema in `apps/api/src/validations/`
2. Create repository methods in `apps/api/src/repositories/`
3. Create service in `apps/api/src/services/`
4. Create controller in `apps/api/src/controllers/`
5. Create route in `apps/api/src/routes/`
6. Add tests in `apps/api/src/__tests__/`

#### Frontend Page

1. Create page component in `apps/web/src/pages/`
2. Add route in `apps/web/src/App.tsx`
3. Create custom hook if needed in `apps/web/src/hooks/`
4. Add to navigation if needed

#### Database Changes

1. Update `apps/api/prisma/schema.prisma`
2. Run migration: `npm run db:migrate`
3. Update seed if needed
4. Update repository
5. Update service
6. Update types

## Documentation

### Code Comments

- Add JSDoc for public APIs
- Explain complex logic
- Document edge cases
- Add TODO with issue number

Example:
```typescript
/**
 * Creates a new organization for a user
 * @param data - Organization creation data
 * @param userId - ID of the creating user
 * @returns Created organization with owner role assigned
 * @throws ConflictError if organization slug already exists
 */
async createOrganization(data: CreateOrgData, userId: string): Promise<Organization> {
  // Implementation
}
```

### API Documentation

Update API_DOCUMENTATION.md when:
- Adding new endpoints
- Changing request/response format
- Adding new errors
- Modifying authentication

### README Updates

Update README.md when:
- Adding major features
- Changing setup process
- Adding dependencies
- Changing architecture

## Testing Guidelines

### Unit Tests

```typescript
import { describe, it, expect } from 'vitest';
import { userService } from '@/services/userService';

describe('UserService', () => {
  it('should create a user successfully', async () => {
    const userData = {
      email: 'test@example.com',
      password: '<set-locally>',
      firstName: 'Test',
      lastName: 'User',
    };

    const user = await userService.create(userData);

    expect(user.email).toBe(userData.email);
    expect(user.firstName).toBe(userData.firstName);
  });
});
```

### Integration Tests

```typescript
import request from 'supertest';
import { app } from '@/server';

describe('POST /api/auth/register', () => {
  it('should register a new user', async () => {
    const response = await request(app)
      .post('/api/auth/register')
      .send({
        email: 'newuser@example.com',
        password: '<set-locally>',
        firstName: 'New',
        lastName: 'User',
      });

    expect(response.status).toBe(201);
    expect(response.body.success).toBe(true);
    expect(response.body.data.user.email).toBe('newuser@example.com');
  });
});
```

## Getting Help

- Check existing issues
- Read documentation
- Ask in discussions
- Contact maintainers

## License

By contributing, you agree that your contributions will be licensed under the MIT License.

---

Thank you for contributing to EKOS! 🎉
