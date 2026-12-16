import { Route, Routes } from 'react-router'
import { Status } from './pages/Status'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Status />} />
    </Routes>
  )
}
