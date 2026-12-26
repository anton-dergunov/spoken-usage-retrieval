/**
 * The address to move to so that every clip plays, or null when this one is fine.
 *
 * YouTube refuses to play some videos on a page opened by IP address, although they play on
 * localhost.
 */
export function playableAddress(href: string): string | null {
  const url = new URL(href);
  if (url.hostname !== "127.0.0.1") return null;
  url.hostname = "localhost";
  return url.href;
}
