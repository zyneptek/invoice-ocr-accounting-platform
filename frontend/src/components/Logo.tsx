import { Link } from 'react-router-dom'
import { useAuthStore } from '../store/authStore'
import { getRoleHome } from '../utils/routes'

export default function Logo({ className = '' }: { className?: string }) {
  const { user } = useAuthStore()
  const home = user ? getRoleHome(user.role) : '/login'
  return (
    <Link to={home} className={`flex items-center select-none ${className}`}>
      <span className="font-extrabold text-zinc-900 text-[17px] tracking-tight leading-none">artı</span>
      <span className="font-extrabold text-emerald-600 text-[20px] leading-none -mt-[2px]">+</span>
    </Link>
  )
}
