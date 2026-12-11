// Example steps file. Keep your own outside the repo you are shooting.
// Run from that repo:  bun <skill folder>/scripts/shots.ts steps.ts --out ./pr-shots
export default {
    base: "http://localhost:3000",          // the app must already be running
    start: "/",
    hide: ["#debug"],                        // dev-only elements to hide on every page
    mask: { "Real Person Name": "Test Owner" }, // text swapped before every shot
    // as: "Test User A",                    // optional: needs a signIn function that returns cookies for that test person
    steps: [
        { caption: "My files", show: ["Remove my access"], shot: "my-files" },
        { do: "click", on: "Remove my access", caption: "One click removes access",
          show: ["Access removed"], shot: "removed", crop: "body" },
        { go: "/two.html", caption: "The owner's view", show: ["Shared with 2 people"] },
    ],
};
