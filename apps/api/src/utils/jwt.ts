import 'dotenv/config';
import { randomBytes, randomUUID } from 'node:crypto';
import jwt from 'jsonwebtoken';
import { UnauthorizedError } from './errors';

function signingKey(name: string): string {
  const key = process.env[name];
  if (!key && process.env.NODE_ENV === 'test') return randomBytes(32).toString('hex');
  if (!key || key.length < 32 || /change[_-]?me|your-|replace-|change-in-production/i.test(key))
    throw new Error('Set a unique random signing key for ' + name);
  return key;
}
const JWT_SECRET = signingKey('JWT_SECRET');
const JWT_REFRESH_SECRET = signingKey('JWT_REFRESH_SECRET');
if (JWT_SECRET === JWT_REFRESH_SECRET) throw new Error('JWT keys must differ');
const JWT_EXPIRY = (process.env.JWT_EXPIRY || '15m') as string;
const JWT_REFRESH_EXPIRY = (process.env.JWT_REFRESH_EXPIRY || '7d') as string;

export interface JwtPayload {
  userId: string;
  email: string;
  organizationId?: string;
}

export const jwtService = {
  generateAccessToken(payload: JwtPayload): string {
    return jwt.sign(payload, JWT_SECRET, {
      expiresIn: JWT_EXPIRY,
    } as jwt.SignOptions);
  },

  generateRefreshToken(payload: JwtPayload): string {
    return jwt.sign(payload, JWT_REFRESH_SECRET, {
      jwtid: randomUUID(),
      expiresIn: JWT_REFRESH_EXPIRY,
    } as jwt.SignOptions);
  },

  verifyAccessToken(token: string): JwtPayload {
    try {
      return jwt.verify(token, JWT_SECRET, { algorithms: ['HS256'] }) as JwtPayload;
    } catch {
      throw new UnauthorizedError('Invalid or expired token');
    }
  },

  verifyRefreshToken(token: string): JwtPayload {
    try {
      return jwt.verify(token, JWT_REFRESH_SECRET, { algorithms: ['HS256'] }) as JwtPayload;
    } catch {
      throw new UnauthorizedError('Invalid or expired refresh token');
    }
  },

  decodeToken(token: string): JwtPayload | null {
    try {
      return jwt.decode(token) as JwtPayload;
    } catch {
      return null;
    }
  },
};
