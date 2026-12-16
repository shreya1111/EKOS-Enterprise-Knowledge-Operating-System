export const API_CONFIG = {
  BASE_URL: '/api', // Auth API - Override with import.meta.env.VITE_API_URL
  DOCUMENT_API_URL: '/api/v1', // Document API - Override with import.meta.env.VITE_DOCUMENT_API_URL
  TIMEOUT: 30000,
};

export const APP_CONFIG = {
  NAME: 'EKOS',
  DESCRIPTION: 'Enterprise Knowledge Operating System',
  VERSION: '1.0.0',
};

export const AUTH_CONFIG = {
  TOKEN_KEY: 'ekos_access_token',
  REFRESH_KEY: 'ekos_refresh_token',
};
