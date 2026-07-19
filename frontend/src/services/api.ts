import axios from 'axios'
import { useAuthStore } from '../store/authStore'
import { useToastStore } from '../store/toastStore'

const api = axios.create({
  baseURL: 'http://localhost:8000',
})

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status
    if (status === 401) {
      useAuthStore.getState().logout()
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    } else if (status >= 400) {
      const detail = error.response?.data?.detail
      const msg = typeof detail === 'string' ? detail : 'Bir hata oluştu.'
      useToastStore.getState().addToast('error', msg)
    }
    return Promise.reject(error)
  }
)

export interface DocumentOut {
  id: string
  file_name: string
  file_type: string
  status: string
  confidence_score: number | null
  risk_flags: string[] | null
  created_at: string
  ocr_data?: { doc_date?: string | null; [key: string]: any } | null
}

export interface Partnership {
  id: string
  status: 'pending' | 'active' | 'rejected'
  freelancer_id: string
  accountant_id: string
  invited_at: string
  accepted_at: string | null
  accountant_email: string | null
  accountant_name: string | null
  freelancer_email: string | null
  freelancer_name: string | null
}

export const getMyPartnership = () => api.get<Partnership | null>('/partnerships/me')
export const inviteAccountant = (accountant_email: string) =>
  api.post<Partnership>('/partnerships/invite', { accountant_email })
export const getPendingInvites = () => api.get<Partnership[]>('/partnerships/pending')
export const acceptInvite = (id: string) => api.post<Partnership>(`/partnerships/${id}/accept`)
export const rejectInvite = (id: string) => api.post<Partnership>(`/partnerships/${id}/reject`)

export const uploadDocuments = (files: File[]) => {
  const form = new FormData()
  files.forEach((f) => form.append('files', f))
  return api.post<DocumentOut[]>('/documents/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export const getDocuments = (status?: string) =>
  api.get<DocumentOut[]>('/documents', { params: status ? { status } : {} })

export const reuploadDocument = (documentId: string, file: File) => {
  const form = new FormData()
  form.append('file', file)
  return api.post<DocumentOut>(`/documents/${documentId}/reupload`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

// Tax
export interface TaxSummary {
  period_label: string
  income: number
  expense: number
  net_income: number
  foreign_income: number
  foreign_exemption: number
  genc_girisimci_eligible: boolean
  genc_girisimci_exemption: number
  taxable_income: number
  vat_collected: number
  vat_deductible: number
  vat_payable: number
  stopaj_total: number
  provisional_tax: number
  provisional_tax_after_stopaj: number
  income_tax_estimate: number
}
export const getTaxSummary = (year?: number, quarter?: number) =>
  api.get<TaxSummary>('/tax/summary', { params: { year, quarter } })

export const getAccountantTaxSummary = (freelancerId: string, year?: number, quarter?: number) =>
  api.get<TaxSummary>('/accountant/tax/summary', { params: { freelancer_id: freelancerId, year, quarter } })

export interface DashboardStats {
  by_status: Record<string, number>
  monthly: { month: string; label: string; count: number }[]
  total: number
}
export const getDashboardStats = () => api.get<DashboardStats>('/tax/stats')
export const getDashboardSummary = () =>
  api.get<{ period: string; income: number; expense: number; vat_payable: number; provisional_tax: number; income_tax_estimate: number }>('/tax/dashboard')

// Notifications
export interface NotificationItem {
  id: string
  type: string
  message: string
  document_id: string | null
  is_read: boolean
  created_at: string
}
export const getNotifications = () => api.get<NotificationItem[]>('/notifications/')
export const getUnreadCount = () => api.get<{ count: number }>('/notifications/unread-count')
export const markNotificationRead = (id: string) => api.put(`/notifications/${id}/read`)
export const markAllRead = () => api.put('/notifications/read-all')

// Accountant
export interface MizanRow { account_code: string; borc: number; alacak: number; bakiye: number }
export const getMizan = (year?: number, quarter?: number, freelancer_id?: string) =>
  api.get<{ period: string; rows: MizanRow[] }>('/accountant/mizan', { params: { year, quarter, freelancer_id } })
export const exportExcel = (year?: number, quarter?: number, freelancer_id?: string) =>
  api.get('/accountant/export', { params: { year, quarter, freelancer_id }, responseType: 'blob' })

export default api
