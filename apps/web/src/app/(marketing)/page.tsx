export const dynamic = 'force-static';

export default function HomePage() {
  return (
    <main style={{ maxWidth: '42rem', margin: '4rem auto' }}>
      <h1 style={{ fontSize: '1.875rem', fontWeight: 600, marginBottom: '0.5rem' }}>ShiftPulse</h1>
      <p style={{ color: '#4b5563', lineHeight: 1.6 }}>
        Local foundation stack is running behind a single edge origin.
      </p>
    </main>
  );
}
