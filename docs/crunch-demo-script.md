# Presenter's script: the Blazin' Chili Lime recall

<!-- Written by demo/recall-surge/play.py from story.json. Edit story.json, then run: python3 demo/recall-surge/play.py script docs/crunch-demo-script.md -->

A snack recall floods the phone line. In 14 minutes the audience sees the surge build, an allergic reaction reach a supervisor in seconds, and the line come back under control. Every caller is made up.

## Two ways to run it

| | Simulated calls | Real calls |
| --- | --- | --- |
| What it shows | The full surge, with every alert, on the live dashboard | One or two callers, from greeting to agent |
| What you need | An AWS sign-in on this computer | A phone, and someone signed in as an agent |
| What it proves | Alerts, dashboard, metrics, alarms | The voice assistant, routing, recording, and Contact Lens |

Use both: start the simulated surge, then call in yourself while the dashboard is busy.

Simulated calls are events, not phone calls. They do not reach the assistant, the queues in Amazon Connect, or an agent, and there is nothing to record. The dashboard marks them *simulated*.

## Before you start

1. Open the dashboard. `terraform output supervisor_dashboard_url` prints its address. Set auto refresh to 10 seconds.
2. The first time, CloudWatch asks for permission to run the function that draws "Callers right now". Allow it.
3. Sign in to Amazon Connect as an agent in a second window if you plan to make real calls.
4. Start the story:

   ```bash
   python3 demo/recall-surge/play.py send
   ```

   It runs in real time and takes 14 minutes. `--speed 3` finishes in about 5, with waits shortened to match. Press Ctrl+C to stop.

To rehearse with nothing deployed, save the same story as a page and open it:

```bash
python3 demo/recall-surge/play.py preview preview.html
```

## What happens, minute by minute

| Time | What happens | What to say or point at |
| --- | --- | --- |
| 0:00 | **Crunch Co.:** An ordinary Tuesday. The assistant is answering order questions by itself. |  |
| 0:10 | Aiko Tanaka calls. | The assistant answers an order question with no agent involved. |
| 1:00 | Lucía Benítez calls. | The same thing in Spanish, without choosing a language from a menu. |
| 2:30 | **Crunch Co.:** Crunch Co. recalls Blazin' Chili Lime. Lots 4417 and 4418 contain undeclared peanuts. Do not eat them. |  |
| 2:55 | Maya Okafor calls. | A platinum customer has cases of the recalled chips at an event. She jumps the line, gets angry, and is won back. |
| 3:20 | Diego Marín calls. | A Spanish-speaking caller reports an allergic reaction. This is the call that matters most, and the alert has to be instant. |
| 4:10 | **Dashboard:** Seven recall calls joined the line in under a minute. The recall surge alarm turns red shortly after. |  |
| 4:20 | Priya Raman calls. | Priya's lot is on the list only because of a wrong date on the bag, so this call is quick to calm. |
| 4:25 | Alert: Upset caller: Maya Okafor (platinum VIP) | The caller moves up the board with an alert. |
| 4:44 | Alert: Possible illness reported: Diego Marin | The caller jumps to the top of the board, marked in red. |
| 4:50 | Alert: Caller asked for a manager or wants to leave: Maya Okafor (platinum VIP) | The caller moves up the board with an alert. |
| 5:00 | Sam Delacroix calls. | Sam waited over two minutes and hangs up unhappy. Not every call is saved, and this one goes to a supervisor for a callback. |
| 5:12 | Alert: Upset caller: Diego Marin | The caller moves up the board with an alert. |
| 5:20 | **Supervisor:** The supervisor sees the illness alert and joins Diego's call to back up Mateo. |  |
| 6:00 | **Supervisor:** The supervisor moves Jordan and Lee from Orders and Support to Recall. |  |
| 7:20 | **Assistant:** A caller takes the offer of a callback and keeps their place in line. |  |
| 8:22 | Alert: Upset caller: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 8:37 | Alert: Caller asked for a manager or wants to leave: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 8:50 | Alert: Upset caller: Unknown caller | The caller moves up the board with an alert. |
| 10:20 | **Dashboard:** Sam's call ended badly, so it lands on the follow-up list. |  |
| 10:20 | Alert: Call ended with the caller still upset: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 11:30 | **Dashboard:** Nobody is waiting on the recall line. |  |
| 13:40 | **Crunch Co.:** Back to normal. The assistant is handling most calls again. |  |

By the end: 33 calls, 23 handled by agents, 7 by the assistant alone, 2 callers who hung up waiting, 1 callback booked, 4 upset callers of whom 3 calmed down. The longest wait before an agent answered was 2:38.

## The calls, word for word

To act one out on a real phone, read the caller's lines. The words in the alert calls match the Contact Lens rules, so the alerts should fire. Upset and calmer alerts depend on how Contact Lens scores the last minute, so sound like you mean it and allow up to a minute. Your own number isn't in the demo's customer list, so the assistant won't greet you by name.

### Aiko Tanaka (English, order status)

The assistant answers an order question with no agent involved.

- 0:18 **Assistant:** Hi Aiko, thanks for calling Crunch Co. How can I help?
- 0:26 **Aiko:** Where's my Maple Pecan order?
- 0:34 **Assistant:** Order 20409 has shipped with QuickCrate. It should reach you tomorrow.
- 0:46 **Aiko:** Perfect, thank you.

### Lucía Benítez (Spanish, platinum VIP, order status)

The same thing in Spanish, without choosing a language from a menu.

- 1:08 **Assistant:** Hola Lucía, gracias por llamar a Crunch Co. ¿En qué le puedo ayudar?
- 1:18 **Lucía:** ¿Ya viene mi pedido?
- 1:26 **Assistant:** Sí, su pedido 20419 está en camino y llega hoy.
- 1:40 **Lucía:** Qué bueno, gracias.

### Maya Okafor (English, platinum VIP, recall)

A platinum customer has cases of the recalled chips at an event. She jumps the line, gets angry, and is won back.

- 3:04 **Maya:** I just saw the recall. I have cases of these chips.
- 3:16 **Assistant:** I'm sorry, Maya. Two of your orders are from a recalled lot. I'll get you to a person right away.
- 3:52 **Renee:** Hi Maya, this is Renee. I can see both orders here.
- 4:06 **Maya:** I served these to two hundred people at a conference. This is completely unacceptable.
- 4:22 **Maya:** I'm furious. Nobody called me. I found out from the news.
- 4:25 *Alert: Upset caller.*
- 4:48 **Maya:** I want to speak to a manager.
- 4:50 *Alert: Caller asked for a manager or wants to leave.*
- 5:06 **Renee:** You're right, we should have called you first. My supervisor can see this call, and I'm fixing it now.
- 5:40 **Renee:** Both orders are refunded in full, and I'm sending you a notice you can forward to your guests today.
- 6:20 **Maya:** Okay. That notice is exactly what I need.
- 6:38 **Maya:** Thank you, Renee. You've been really great about this.
- 6:42 *Alert: Caller has calmed down.*
- 8:05 *Alert: Call started badly and ended well.*

### Diego Marín (Spanish, recall)

A Spanish-speaking caller reports an allergic reaction. This is the call that matters most, and the alert has to be instant.

- 3:28 **Diego:** Llamo por las papas de chile y limón, las del retiro.
- 3:40 **Assistant:** Entiendo. Le comunico con una persona ahora mismo.
- 4:26 **Mateo:** Hola Diego, soy Mateo. ¿Están todos bien?
- 4:40 **Diego:** No. Mi hija tuvo una reacción alérgica después de comerlas.
- 4:44 *Alert: Possible illness reported.*
- 4:54 **Mateo:** ¿Tiene dificultad para respirar? Si es así, cuelgue y llame al 911 ya.
- 5:08 **Diego:** Ya respira bien. Estamos con el doctor. Pero estoy muy enojado, la bolsa no dice nada de cacahuate.
- 5:12 *Alert: Upset caller.*
- 5:36 **Mateo:** Tiene toda la razón, y lo siento mucho. Abrí un caso urgente y mi supervisora está en la llamada.
- 6:20 **Mateo:** Le mando un correo con el número de lote para su doctor. Guarde la bolsa, por favor.
- 7:05 **Diego:** Bueno. Gracias por ayudarme tan rápido, de verdad.
- 7:10 *Alert: Caller has calmed down.*
- 8:45 *Alert: Call started badly and ended well.*

### Priya Raman (English, gold VIP, recall)

Priya's lot is on the list only because of a wrong date on the bag, so this call is quick to calm.

- 5:18 **Omar:** Hi Priya. Your bags are from lot 4423. The peanut problem isn't in that lot. The date on the bag is wrong.
- 5:36 **Priya:** Oh, that's a relief. So they're safe?
- 5:50 **Omar:** Yes, once you check the date with me. I can also refund them if you'd rather.

### Sam Delacroix (English, gold VIP, recall)

Sam waited over two minutes and hangs up unhappy. Not every call is saved, and this one goes to a supervisor for a callback.

- 7:54 **Omar:** Hi Sam, sorry about the wait.
- 8:02 **Sam:** I've been a gold member for six years and I sat on hold for this?
- 8:18 **Sam:** This is ridiculous. I'm so tired of it.
- 8:22 *Alert: Upset caller.*
- 8:34 **Sam:** Just cancel my subscription.
- 8:37 *Alert: Caller asked for a manager or wants to leave.*
- 9:00 **Omar:** I can do that. Before I do, may I refund the 36 bags?
- 9:22 **Sam:** Fine. Refund it and cancel it.
- 10:20 *Alert: Call ended with the caller still upset.*

## What a full run costs in real calls

Acting out all 33 calls by phone would be about 92 call minutes. At AWS's list price of $0.038 a minute that is about $3.49, plus phone charges. Sending them as simulated calls costs less than a cent.
