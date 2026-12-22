import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      '@ekos/ui': path.resolve(__dirname, '../../packages/ui/src'),
      '@ekos/types': path.resolve(__dirname, '../../packages/types/src'),
      '@ekos/shared': path.resolve(__dirname, '../../packages/shared/src'),
      '@ekos/config': path.resolve(__dirname, '../../packages/config/src'),
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api/v1': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/api': {
        target: 'http://localhost:4000',
        changeOrigin: true,
      },
    },
  },
});
