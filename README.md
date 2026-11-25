# BeachRooms

**Find an empty classroom to study in at Cal State Long Beach.**

**[beachrooms.io](https://beachrooms.io)**

![BeachRooms campus map showing classroom availability by building](docs/screenshot.png)

## Purpose 

Finding somewhere to study at CSULB between classes is harder than it should be. The library fills up, while dozens of classrooms across campus sit empty for hours. But there's no way to know which ones are free without walking from building to building and checking doors.

BeachRooms answers one question: which classrooms are free right now, and for how long?

## How to use

CSULB publishes the room and time of every class it offers. BeachRooms loads that schedule each semester and works backward from it: if a building is open and no class is scheduled in a room, that room is probably free.

The schedule can't know everything, so students who sign in can report whether a room was actually free at a given time. Each report is tied to a specific weekday and time slot, so other students can see whether a room is really usable when they want it.

## Features 

- **See what's open now.** Each building on the map is colored by how many of its rooms are free. Tap a room to see "Free until 2:30 PM" or "In use until 11:50 AM," along with the day's full class timeline.
- **Plan ahead.** Pick any date and time to see what will be free then.
- **Find other study spots.** Library floors and Horn Center study areas are included, labeled quiet or collaborative.
- **Share what you know.** Rate whether a room was really free, leave tips, and save your favorite rooms.
- **Check parking.** Student and employee lots are on the same map.

It works on phones and desktops, with search across every building and room.

## Limitations 

BeachRooms only knows what's on the published class schedule. It doesn't account for finals schedules, holidays, cancelled classes, or events, and an empty room might still be locked. Treat it as a good guess, not a guarantee.

## Built with 

Next.js, TypeScript, Supabase (PostgreSQL), and Mapbox GL JS, with a Python scraper for the class schedule. Hosted on Vercel.

---

BeachRooms is a student project and isn't affiliated with or endorsed by California State University, Long Beach.
