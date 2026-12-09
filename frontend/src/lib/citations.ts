/** Turns "[2]" markers into links the Markdown renderer hands back to us. */
export function linkCitations(text: string): string {
  return text.replace(/\[(\d{1,3})\](?!\()/g, '[$1](#cite-$1)')
}
