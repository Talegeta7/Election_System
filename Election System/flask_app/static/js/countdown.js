function updateCountdown() {
    fetch('/api/election_status')
        .then(r => r.json())
        .then(data => {
            const statusSpan = document.getElementById('status');
            const timerP = document.getElementById('timer');
            if (data.status === 'no_election') {
                statusSpan.textContent = 'No election configured';
                timerP.textContent = '';
                return;
            }
            statusSpan.textContent = data.status.replace('_', ' ');
            if (data.status === 'not_started') {
                const days = Math.floor(data.seconds_remaining / 86400);
                const hours = Math.floor((data.seconds_remaining % 86400) / 3600);
                const minutes = Math.floor((data.seconds_remaining % 3600) / 60);
                const secs = data.seconds_remaining % 60;
                timerP.textContent = `Voting starts in: ${days}d ${hours}h ${minutes}m ${secs}s`;
            } else if (data.status === 'active') {
                const hours = Math.floor(data.seconds_remaining / 3600);
                const minutes = Math.floor((data.seconds_remaining % 3600) / 60);
                const secs = data.seconds_remaining % 60;
                timerP.textContent = `Voting ends in: ${hours}h ${minutes}m ${secs}s`;
            } else if (data.status === 'ended') {
                timerP.textContent = 'Voting has ended.';
            }
        });
}
updateCountdown();
setInterval(updateCountdown, 30000);