import { fileURLToPath } from 'node:url';
import { includeIgnoreFile } from 'eslint/config';
import js from '@eslint/js';
import globals from 'globals';
import vue from 'eslint-plugin-vue';
import prettier from 'eslint-plugin-prettier/recommended';

export default [
  includeIgnoreFile(fileURLToPath(new URL('.gitignore', import.meta.url))),
  js.configs.recommended,
  ...vue.configs['flat/essential'],
  prettier,
  {
    files: ['**/*.{js,mjs,cjs,vue}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: { ...globals.browser, ...globals.node },
    },
    linterOptions: { reportUnusedDisableDirectives: 'error' },
    // A component used without its import is drawn as an unknown tag: no error,
    // no button, and the tests still pass (SB-2248).
    rules: {
      'vue/no-undef-components': [
        'error',
        { ignorePatterns: ['RouterLink', 'RouterView'] },
      ],
    },
  },
  {
    files: ['src/__tests__/**/*.js'],
    languageOptions: { globals: globals.vitest },
  },
  {
    files: ['src/sw.js'],
    languageOptions: { globals: globals.serviceworker },
  },
];
