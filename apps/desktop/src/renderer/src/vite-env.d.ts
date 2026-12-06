/// <reference types="vite/client" />

// Asset module declarations — importing an image yields its resolved URL string.
declare module '*.gif' {
  const src: string
  export default src
}
declare module '*.png' {
  const src: string
  export default src
}
declare module '*.svg' {
  const src: string
  export default src
}
