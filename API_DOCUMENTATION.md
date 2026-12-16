# API Documentation

Base URL: `http://localhost:4000/api`

## Authentication

All authenticated endpoints require a Bearer token in the Authorization header:
```
Authorization: Bearer <access_token>
```

Organization-specific endpoints also require:
```
x-organization-id: <organization_id>
```

## Endpoints

### Authentication

#### POST /auth/register
Register a new user account.

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "<set-locally>",
  "firstName": "John",
  "lastName": "Doe",
  "organizationName": "My Organization" // Optional
}
```

**Response:** (201 Created)
```json
{
  "success": true,
  "message": "User registered successfully",
  "data": {
    "user": {
      "id": "uuid",
      "email": "user@example.com",
      "firstName": "John",
      "lastName": "Doe",
      "isEmailVerified": false,
      "isActive": true,
      "createdAt": "2024-01-01T00:00:00.000Z"
    },
    "accessToken": "jwt_token"
  }
}
```

#### POST /auth/login
Authenticate and receive access token.

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "<set-locally>"
}
```

**Response:** (200 OK)
```json
{
  "success": true,
  "message": "Login successful",
  "data": {
    "user": { /* user object */ },
    "accessToken": "jwt_token"
  }
}
```

#### POST /auth/logout
Logout and invalidate refresh token.

**Response:** (200 OK)
```json
{
  "success": true,
  "message": "Logged out successfully"
}
```

#### POST /auth/refresh
Refresh access token using refresh token (from cookie).

**Response:** (200 OK)
```json
{
  "success": true,
  "message": "Token refreshed successfully",
  "data": {
    "accessToken": "new_jwt_token"
  }
}
```

#### GET /auth/me
Get current authenticated user.

**Headers:** `Authorization: Bearer <token>`

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "user": { /* user object */ }
  }
}
```

### Organizations

#### POST /organizations
Create a new organization.

**Headers:** `Authorization: Bearer <token>`

**Request Body:**
```json
{
  "name": "My Organization",
  "description": "Optional description",
  "logoUrl": "https://example.com/logo.png" // Optional
}
```

**Response:** (201 Created)
```json
{
  "success": true,
  "message": "Organization created successfully",
  "data": {
    "organization": {
      "id": "uuid",
      "name": "My Organization",
      "slug": "my-organization",
      "description": "Optional description",
      "createdAt": "2024-01-01T00:00:00.000Z"
    }
  }
}
```

#### GET /organizations
Get all organizations for the current user.

**Headers:** `Authorization: Bearer <token>`

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "organizations": [
      {
        "id": "uuid",
        "userId": "uuid",
        "organizationId": "uuid",
        "roleId": "uuid",
        "organization": { /* organization object */ },
        "role": { /* role object */ }
      }
    ]
  }
}
```

#### GET /organizations/:id
Get organization details.

**Headers:** `Authorization: Bearer <token>`

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "organization": { /* organization object */ }
  }
}
```

#### PUT /organizations/:id
Update organization (Owner/Admin only).

**Headers:** 
- `Authorization: Bearer <token>`
- `x-organization-id: <organization_id>`

**Request Body:**
```json
{
  "name": "Updated Name",
  "description": "Updated description"
}
```

**Response:** (200 OK)
```json
{
  "success": true,
  "message": "Organization updated successfully",
  "data": {
    "organization": { /* updated organization */ }
  }
}
```

#### POST /organizations/:id/invite
Invite a user to organization (Owner/Admin/Manager only).

**Headers:** 
- `Authorization: Bearer <token>`
- `x-organization-id: <organization_id>`

**Request Body:**
```json
{
  "userId": "uuid",
  "roleSlug": "employee" // owner, admin, manager, employee, viewer
}
```

**Response:** (200 OK)
```json
{
  "success": true,
  "message": "User invited successfully"
}
```

### Teams

#### POST /teams
Create a new team.

**Headers:** 
- `Authorization: Bearer <token>`
- `x-organization-id: <organization_id>`

**Request Body:**
```json
{
  "name": "Engineering Team",
  "description": "Optional description"
}
```

**Response:** (201 Created)
```json
{
  "success": true,
  "message": "Team created successfully",
  "data": {
    "team": {
      "id": "uuid",
      "name": "Engineering Team",
      "organizationId": "uuid",
      "createdAt": "2024-01-01T00:00:00.000Z"
    }
  }
}
```

#### GET /teams
Get all teams in organization.

**Headers:** 
- `Authorization: Bearer <token>`
- `x-organization-id: <organization_id>`

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "teams": [ /* array of teams */ ]
  }
}
```

#### GET /teams/:id
Get team details.

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "team": { /* team object */ }
  }
}
```

#### POST /teams/:id/members
Add member to team.

**Request Body:**
```json
{
  "userId": "uuid",
  "roleSlug": "employee"
}
```

**Response:** (200 OK)
```json
{
  "success": true,
  "message": "Member added successfully"
}
```

#### GET /teams/:id/members
Get team members.

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "members": [ /* array of team members */ ]
  }
}
```

### Roles

#### GET /roles
Get all roles (system roles or organization-specific if x-organization-id is provided).

**Headers:** `Authorization: Bearer <token>`

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "roles": [
      {
        "id": "uuid",
        "name": "Owner",
        "slug": "owner",
        "description": "Full access",
        "isSystem": true
      }
    ]
  }
}
```

### Permissions

#### GET /permissions
Get all available permissions.

**Headers:** `Authorization: Bearer <token>`

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "permissions": [
      {
        "id": "uuid",
        "name": "View Organization",
        "slug": "organization:view",
        "resource": "organization",
        "action": "view"
      }
    ]
  }
}
```

#### GET /permissions/me
Get current user's permissions in the current organization.

**Headers:** 
- `Authorization: Bearer <token>`
- `x-organization-id: <organization_id>`

**Response:** (200 OK)
```json
{
  "success": true,
  "data": {
    "permissions": [ /* array of user permissions */ ]
  }
}
```

## Error Responses

All errors follow this format:

```json
{
  "success": false,
  "message": "Error description"
}
```

### Common Status Codes
- `400` - Bad Request (validation error)
- `401` - Unauthorized (not authenticated)
- `403` - Forbidden (insufficient permissions)
- `404` - Not Found
- `409` - Conflict (duplicate resource)
- `429` - Too Many Requests (rate limited)
- `500` - Internal Server Error

### Validation Errors

```json
{
  "success": false,
  "message": "Validation failed",
  "errors": [
    {
      "field": "email",
      "message": "Invalid email address"
    }
  ]
}
```
