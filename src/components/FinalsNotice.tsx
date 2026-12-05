import Image from "next/image";

export default function FinalsNotice() {
    return (
        <main className="h-dvh flex flex-col items-center justify-center bg-gradient-to-b from-background to-muted px-4">
            <Image
                src="/assets/logo/logo.png"
                alt="BeachRooms"
                width={280}
                height={56}
                priority
                className="mb-6 h-12 w-auto"
            />
            <div className="max-w-md text-center space-y-4 text-balance">
                <p className="text-muted-foreground">Good luck with finals!! No study spots are listed for this week because I don&apos;t have access
                    to the finals week schedules. You got this! See you next semester :)</p>
            </div>
        </main>
    );
}  