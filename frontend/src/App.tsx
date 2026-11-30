// 【负责人 C】路由根: React Router,10 个页面路由(见 代码实现.md §8)
// 路由守卫: 未登录跳 /login (读 authStore)
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<div>LoginPage TODO(C)</div>} />
        <Route path="/" element={<div>TasksListPage TODO(C)</div>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
