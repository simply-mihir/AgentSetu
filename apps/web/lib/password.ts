/** The server's password rules, so people see them while typing. */
export const PASSWORD_RULES = [
  { label: '8 characters', test: (password: string) => password.length >= 8 },
  { label: 'an uppercase letter', test: (password: string) => /[A-Z]/.test(password) },
  { label: 'a number', test: (password: string) => /\d/.test(password) },
]
