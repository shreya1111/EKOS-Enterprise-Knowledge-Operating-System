export const API_CONFIG = {
  BASE_URL: 'http://localhost:4000/api', // Override this in your app using import.meta.env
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
