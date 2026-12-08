import { defineStore } from 'pinia'

// Read once from the boot data the server put on the page.
export const useSession = defineStore('session', {
  state: () => ({
    user: window.user || '',
    fullname: window.user_fullname || '',
    companyName: window.company_name || '',
    isAdmin: Boolean(window.is_admin),
    companyId: window.company || '',
  }),
})
