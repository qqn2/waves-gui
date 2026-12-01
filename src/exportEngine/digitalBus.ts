export const MAX_BITS = 16_384;

export function busBits(label: string, imported: boolean): string | null {
  const value = label.trim().toLowerCase();
  if (/^[xz]$/.test(value)) return value;
  if (/^0b[01xz]+$/.test(value)) return value.slice(2);
  if (/^0x[0-9a-fxz]+$/.test(value)) {
    return Array.from(value.slice(2), c => c === 'x' || c === 'z'
      ? c.repeat(4) : parseInt(c, 16).toString(2).padStart(4, '0')).join('');
  }
  if (imported && /^[01xz]+$/.test(value)) return value;
  return /^\d+$/.test(value) ? BigInt(value).toString(2) : null;
}
