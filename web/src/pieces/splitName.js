// "Masala Dosa (Large)" -> name "Masala Dosa", size "Large"
export function splitName(fullName) {
  const [name, rest] = fullName.split(' (')
  return { name, size: rest ? rest.replace(')', '') : '' }
}
