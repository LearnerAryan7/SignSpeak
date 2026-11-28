import '../index.css';
import '../App.css';

export const metadata = {
  title: 'SignSpeak | Classroom Assistant',
  description: 'Sign language and speech-to-text classroom assistant.',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
