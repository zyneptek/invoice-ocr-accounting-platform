export const ROLE_HOME: Record<'freelancer' | 'accountant', string> = {
  freelancer: '/dashboard',
  accountant: '/accountant/home',
}

export const getRoleHome = (role: 'freelancer' | 'accountant') => ROLE_HOME[role]
