import { defineConfig } from 'vitest/config';
import path from 'path';

export default defineConfig({
  test: {
    globals: true,
    environment: 'node',
    // Only run TypeScript sources; `dist/` contains stale compiled copies of
    // the same test files from previous `npm run build` runs, which would
    // otherwise be collected twice (and fail, since the compiled copies
    // resolve '@/...' aliases that only exist at build time via tsc-alias).
    include: ['src/**/*.test.ts'],
    exclude: ['node_modules', 'dist'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'json', 'html'],
      exclude: ['node_modules', 'dist', '**/*.test.ts'],
    },
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
});
