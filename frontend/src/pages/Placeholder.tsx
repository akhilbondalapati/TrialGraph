export function ComingSoon({ title }: { title: string }) {
  return (
    <div className="mx-auto max-w-7xl px-6 py-16">
      <h1 className="text-xl font-semibold text-ink-950">{title}</h1>
      <p className="mt-2 text-sm text-ink-500">This view is implemented in a later milestone.</p>
    </div>
  )
}
