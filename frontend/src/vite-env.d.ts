/// <reference types="vite/client" />

// 让 import.meta.env 有类型(否则 tsc 报 ImportMeta 上不存在 env)
interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
