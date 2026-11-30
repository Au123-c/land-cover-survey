// 【负责人 C】axios 封装: baseURL=import.meta.env.VITE_API_BASE_URL(构建时注入!)
// 请求拦截器带 Bearer token;401 跳登录
// 契约未定前可先用本地 mock JSON 开发(不等人)
import axios from 'axios';

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api/v1',
});

api.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('token');
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});
