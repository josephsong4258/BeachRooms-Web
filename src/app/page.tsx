import RoomsApp from '@/components/RoomsApp';
import FinalsNotice from '@/components/FinalsNotice';
import { campusNow } from '@/lib/campus-time';

// Check the date on every request. Without this, Next prerenders the page at
// build time and the date check would be frozen to whenever it was deployed.
export const dynamic = 'force-dynamic';

// No room data during finals week: exam rooms aren't public, so show a notice
// instead of the app. Campus-local wall-clock dates, compared against
// campusNow() (months are 0-based).
const FINALS_START = new Date(2026, 11, 14); // Mon Dec 14, 2026 — finals begin
const FINALS_END = new Date(2026, 11, 19); // Sat Dec 19 — day after finals end (exclusive)

export default function Home() {
  const now = campusNow();
  return now >= FINALS_START && now < FINALS_END ? <FinalsNotice /> : <RoomsApp />;
}
