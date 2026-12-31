# Model card: QuickBite Voice

| | |
| --- | --- |
| **What it's for** | ordering from Green Bowl's menu by voice, for people who have logged in |
| **What it isn't for** | allergies, complaints, other addresses, anything about money that has already been paid |
| **What it may do by itself** | read prices and ingredients from the list, change the slip, send an order after a clear yes |
| **What it may never do** | send without a yes, call food safe, name a price that isn't on the menu, pretend to be a person |
| **The parts** | ear: Whisper base. Melody: Smart Turn 3.2. Reader: Qwen3 4B, only for difficult sentences. Voice: Piper, en_GB-cori. All on our own server |
| **How good is it?** | 22 of 24 sealed calls right by the automatic check, 21 when a person reads them, no wrong order. We wrote the calls ourselves |
| **For whom is it worse?** | **We don't know, and that's a gap.** The callers in our tests are computer voices with British, Irish, Indian, South African, American, Australian and New Zealand accents. Nobody who stammers, no child, nobody with a cold. Only English |
| **What it often gets wrong** | the first words of a sentence, and numbers that sound like small words (four, for). That's why it repeats everything |
| **When does it jump in too early?** | in 15 of 80 real phone calls (about bank matters) |
| **What we keep** | the words of a call for 30 days, orders for the tax office. Never the sound |
| **How it's watched** | a trace for each call (times only), the exam at each change, a look at ten calls each week |
| **Who's responsible** | Farah Siddiqui, 555-0144 |
| **Written on** | 10 March 2028. Next look: when a model, the menu or a rule changes |
