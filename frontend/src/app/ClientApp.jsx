'use client';

import dynamic from 'next/dynamic';

// The existing application uses browser APIs (localStorage, camera and speech
// recognition), so load it only in the browser and avoid server-side rendering.
const SignSpeakApp = dynamic(() => import('../App.jsx'), {
  ssr: false,
  loading: () => (
    <main className="auth-screen">
      <p>Loading SignSpeak…</p>
    </main>
  ),
});

export default function ClientApp() {
  return <SignSpeakApp />;
}
