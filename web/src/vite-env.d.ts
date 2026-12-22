/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Full address of the API when it is not on the same origin. Leave empty in development. */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
