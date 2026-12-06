import { useState } from 'react'
import Footer from '~/components/Footer'
import ChatButton from '~/components/chat/ChatButton'
import ChatModal from '~/components/chat/ChatModal'
import useServiceInstalledStatus from '~/hooks/useServiceInstalledStatus'
import { SERVICE_NAMES } from '../../constants/service_names'
import { Link, router } from '@inertiajs/react'
import { IconArrowLeft } from '@tabler/icons-react'

export default function AppLayout({
  children,
  compact = false,
}: {
  children: React.ReactNode
  /** Compact header for focused tool pages: a slim title strip instead of the full banner. */
  compact?: boolean
}) {
  const [isChatOpen, setIsChatOpen] = useState(false)
  const aiAssistantInstalled = useServiceInstalledStatus(SERVICE_NAMES.OLLAMA)
  const showBackLink = window.location.pathname !== '/home'

  return (
    <div className="min-h-screen flex flex-col">
      <div className="relative w-full">
        <header
          className="w-full cursor-pointer bg-[#5b1727]"
          onClick={() => router.visit('/home')}
        >
          {compact ? (
            <div className="flex items-center gap-3 border-b-2 border-desert-green px-4 py-3">
              <span className="text-xl font-black tracking-[0.3em] text-text-primary">THE ALCOVE</span>
              <h1 className="text-2xl font-bold text-desert-green">Command Center</h1>
            </div>
          ) : (
            <picture>
              <source media="(min-width: 768px)" srcSet="/the_alcove_banner_wide.svg" />
              <img
                src="/the_alcove_banner_cyber_arm_raised_fist.svg"
                alt="The Alcove"
                className="block h-auto w-full"
              />
            </picture>
          )}
        </header>
        {showBackLink && (
          <Link
            href="/home"
            className="absolute left-4 top-full z-10 mt-3 flex items-center rounded bg-surface-primary/80 px-2 py-1 text-text-secondary hover:text-text-primary"
          >
            <IconArrowLeft className="mr-2" size={24} />
            <p className="text-lg">Back to Home</p>
          </Link>
        )}
      </div>
      <div className="flex-1 w-full bg-desert">{children}</div>
      <Footer />

      {aiAssistantInstalled && (
        <>
          <ChatButton onClick={() => setIsChatOpen(true)} />
          <ChatModal open={isChatOpen} onClose={() => setIsChatOpen(false)} />
        </>
      )}
    </div>
  )
}
