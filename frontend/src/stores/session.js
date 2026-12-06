import { defineStore } from 'pinia'

// Read once from the boot data the server put on the page.
export const useSession = defineStore('session', {
  state: () => ({
    user: window.user || '',
    fullname: window.user_fullname || '',
    companyName: window.company_name || '',
    isAdmin: Boolean(window.is_admin),
    companyId: window.company || '',
    companies: window.companies || [], // only a vendor user gets a list; a tenant user is fixed to their company
  }),
})

export const COMPANY_KEY = 'rai_company'
