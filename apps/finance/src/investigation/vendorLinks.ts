import { withFrom } from '../returnContext';

export function vendorView(params: Record<string, string | number | undefined>, from: string) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value));
  }
  return withFrom('/research/vendors?' + search.toString(), from);
}
