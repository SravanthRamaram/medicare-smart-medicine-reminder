
async function enableNotifications() {
    if (!("Notification" in window)) {
        alert("Your browser does not support notifications.");
        return;
    }

    const permission = await Notification.requestPermission();

    if (permission === "granted") {
        alert("Medicine notifications enabled!");
        checkReminders();
    } else {
        alert("Please allow notifications in browser settings.");
    }
}

async function checkReminders() {
    if (!("Notification" in window)) return;

    if (Notification.permission !== "granted") {
        return;
    }

    try {
        const response = await fetch("/api/due", {
            cache: "no-store"
        });

        if (!response.ok) {
            console.error("Failed to fetch reminders:", response.status);
            return;
        }

        const medicines = await response.json();

        const now = new Date();

        medicines.forEach(medicine => {
            if (!medicine.id || !medicine.time || !medicine.name) {
                return;
            }

            const [hour, minute] = medicine.time.split(":").map(Number);

            if (
                !Number.isInteger(hour) ||
                !Number.isInteger(minute) ||
                hour < 0 || hour > 23 ||
                minute < 0 || minute > 59
            ) {
                return;
            }

            const scheduled = new Date();
            scheduled.setHours(hour, minute, 0, 0);

            const elapsed = now.getTime() - scheduled.getTime();

            // Only notify within 30 minutes of scheduled time.
            if (elapsed < 0 || elapsed >= 30 * 60 * 1000) {
                return;
            }

            // One notification per medicine per scheduled date.
            const dateKey = now.toLocaleDateString("en-CA");
            const notificationKey =
                `medicine-${medicine.id}-${dateKey}-${medicine.time}`;

            if (localStorage.getItem(notificationKey)) {
                return;
            }

            const message =
                `💊 It is time to take ${medicine.name}. ` +
                "Please follow your prescribed medication instructions.";

            try {
                const notification = new Notification(
                    "MediCare Medicine Reminder",
                    {
                        body: message,
                        tag: notificationKey,
                        requireInteraction: true
                    }
                );

                localStorage.setItem(notificationKey, "sent");

                notification.onclick = function () {
                    window.focus();
                    notification.close();
                };

            } catch (error) {
                console.error("Notification failed:", error);
            }
        });

    } catch (error) {
        console.error("Reminder error:", error);
    }
}

// Check immediately and every 15 seconds.
checkReminders();
setInterval(checkReminders, 15000);
