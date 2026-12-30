const urlInput = document.getElementById("replay-url");
const teamSelect = document.getElementById("team");
const playerInput = document.getElementById("player");
const sendButton = document.getElementById("send");
const message = document.getElementById("message");

function report(text, isError = false) {
  message.textContent = text;
  message.classList.toggle("error", isError);
}

async function initialize() {
  try {
    const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    const tabUrl = tabs[0]?.url || "";
    if (tabUrl.startsWith("https://replay.pokemonshowdown.com/")) urlInput.value = tabUrl;
    const response = await fetch(`${ROUTER_URL}/api/teams`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not reach the local router.");
    teamSelect.replaceChildren();
    for (const team of data.teams) {
      const option = document.createElement("option");
      option.value = team.id;
      option.textContent = `${team.name}${team.sheet_configured ? "" : " (local queue only)"}`;
      teamSelect.appendChild(option);
    }
    playerInput.value = data.player_username || "";
    sendButton.disabled = data.teams.length === 0;
    if (!data.teams.length) report("Add a team entry to config.json, then restart the router.", true);
  } catch (error) {
    report(`${error.message} Is the router running?`, true);
  }
}

sendButton.addEventListener("click", async () => {
  sendButton.disabled = true;
  report("Sending…");
  try {
    const response = await fetch(`${ROUTER_URL}/api/replays`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${ROUTER_TOKEN}`,
      },
      body: JSON.stringify({
        replay_url: urlInput.value.trim(),
        team_id: teamSelect.value,
        player: playerInput.value.trim(),
      }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Router rejected the replay.");
    report(data.message || data.status);
  } catch (error) {
    report(error.message, true);
  } finally {
    sendButton.disabled = false;
  }
});

initialize();
