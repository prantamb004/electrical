import { getToken } from '../api'
import { initials } from '../utils'

export default function PersonAvatar({ name, photoUrl, size = 30, radius = 8, className = 'mini-avatar' }) {
  const style = { width: size, height: size, flex: `0 0 ${size}px`, borderRadius: radius, objectFit: 'cover' }
  if (photoUrl) {
    const src = `${photoUrl}?token=${encodeURIComponent(getToken() || '')}`
    return <img className={className} src={src} alt={name || 'Labourer photo'} style={style} loading="lazy" />
  }
  return <div className={className} style={style}>{initials(name)}</div>
}
