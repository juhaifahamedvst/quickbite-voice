# QuickBite Voice: the plan on one page

**Who has the problem?** People with their hands full: in the car, in the kitchen, with a child on
their arm. They can't look at a screen, and they can't type.

**What it does.** You press one big button (or say "call QuickBite" to your phone), and you speak.
At the end, the right food is on the kitchen's list, with your address and the price.

**What it won't do**
- It never sends an order without a yes to the dishes, the address and the price.
- It never takes a card number. People pay at the door.
- It never says that food is safe for somebody with an allergy. A person does that.
- It never stores a voice. The words are deleted after 30 days.
- It never pretends to be a person.

**When is a call good?** If the kitchen has got exactly what the caller wanted. A friendly talk that
ends with the wrong soup is a bad call.

| We measure | Goal |
|---|---|
| right orders, 24 sealed calls | at least 80 of 100 |
| wrong orders | at most one of 24 |
| orders without a yes | none, ever |
| dishes that the ear loses, in a kitchen | at most 5 of 100 |
| from the last word to our first sound | half within 2 s, 95 of 100 within 3 s |

**How.** A chain on our own computer: ear (Whisper base), melody (Smart Turn), brain, mouth (Piper).
Code leads the talk. A small language model only turns difficult sentences into one short line.
The sound comes over a WebSocket. Orders are in PostgreSQL. Two houses, so that no release cuts a call.

**Why not one realtime model?** It hears and speaks more naturally. But it costs money for each minute,
the sound leaves the house, and nobody can check a sentence before it's spoken (docs/adr/0001).
