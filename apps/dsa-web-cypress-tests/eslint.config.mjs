import js from "@eslint/js";
import babelParser from "@babel/eslint-parser";
import globals from "globals";

export default [
    {ignores: ["node_modules/**"]},
    {
        ...js.configs.recommended,
        files: ["**/*.{js,mjs,cjs}"],
        languageOptions: {globals: {...globals.browser, ...globals.node}},
    },
    {
        ...js.configs.recommended,
        files: ["**/*.ts"],
        languageOptions: {
            parser: babelParser,
            parserOptions: {
                requireConfigFile: false,
                babelOptions: {plugins: ["@babel/plugin-syntax-typescript"]},
            },
            globals: {
                ...globals.browser,
                ...globals.node,
                ...globals.mocha,
                Cypress: "readonly",
                cy: "readonly",
            },
        },
        // TypeScript checks unresolved names.
        rules: {"no-undef": "off"},
    },
];
