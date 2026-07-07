import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      '@ekos/ui': path.resolve(__dirname, '../../packages/ui/src'),
      '@ekos/types': path.resolve(__dirname, '../../packages/types/src'),
      '@ekos/shared': path.resolve(__dirname, '../../packages/shared/src'),
      '@ekos/config': path.resolve(__dirname, '../../packages/config/src'),
    },
  },
});
