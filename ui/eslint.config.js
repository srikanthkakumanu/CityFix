import js from '@eslint/js';
import globals from 'globals';
import reactHooks from 'eslint-plugin-react-hooks';
import reactRefresh from 'eslint-plugin-react-refresh';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: ['dist', 'src/types/api.d.ts', 'node_modules'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['**/*.{ts,tsx}'],
    languageOptions: { globals: globals.browser },
    plugins: { 'react-hooks': reactHooks, 'react-refresh': reactRefresh },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      // CLAUDE.md: no `any`, @ts-ignore or @ts-nocheck without a comment saying why.
      '@typescript-eslint/no-explicit-any': 'error',
      '@typescript-eslint/ban-ts-comment': [
        'error',
        {
          'ts-ignore': 'allow-with-description',
          'ts-nocheck': 'allow-with-description',
          minimumDescriptionLength: 10,
        },
      ],
      // The UI never computes a score; keep MAPBOX_API_KEY out of the bundle.
      'no-restricted-syntax': [
        'error',
        {
          selector: 'Literal[value=/MAPBOX_API_KEY/]',
          message: 'ui/ must never reference MAPBOX_API_KEY.',
        },
        {
          selector: "Identifier[name='MAPBOX_API_KEY']",
          message: 'ui/ must never reference MAPBOX_API_KEY.',
        },
      ],
    },
  },
);
