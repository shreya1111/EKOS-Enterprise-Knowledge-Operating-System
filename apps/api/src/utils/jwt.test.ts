import { describe, it, expect } from 'vitest';
import { jwtService } from './jwt';

describe('JWT Service', () => {
  it('should generate access token', () => {
    const payload = { userId: '123', email: 'test@example.com' };
    const token = jwtService.generateAccessToken(payload);
    expect(token).toBeDefined();
    expect(typeof token).toBe('string');
  });

  it('should generate refresh token', () => {
    const payload = { userId: '123', email: 'test@example.com' };
    const token = jwtService.generateRefreshToken(payload);
    expect(token).toBeDefined();
    expect(typeof token).toBe('string');
  });

  it('should verify valid access token', () => {
    const payload = { userId: '123', email: 'test@example.com' };
    const token = jwtService.generateAccessToken(payload);
    const decoded = jwtService.verifyAccessToken(token);
    expect(decoded.userId).toBe(payload.userId);
    expect(decoded.email).toBe(payload.email);
  });
});
