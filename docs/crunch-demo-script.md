# Presenter's script: the Blazin' Chili Lime recall

<!-- Written by demo/recall-surge/play.py from story.json. Edit story.json, then run: python3 demo/recall-surge/play.py script docs/crunch-demo-script.md -->

A snack recall floods the phone line. In 14 minutes the audience sees the surge build, an allergic reaction reach a supervisor in seconds, and the line come back under control. Every caller is made up.

## Two ways to run it

| | Simulated calls | Real calls |
| --- | --- | --- |
| What it shows | The full surge, with every alert, on the live dashboard | One or two callers, from greeting to agent |
| What you need | An AWS sign-in on this computer | A phone, and someone signed in as an agent |
| What it proves | Alerts, dashboard, metrics, and the recall surge alarm | The voice assistant, routing, recording, and Contact Lens |

Use both: start the simulated surge, then call in yourself while the dashboard is busy.

Simulated calls are events, not phone calls. They do not reach the assistant, the queues in Amazon Connect, or an agent, and there is nothing to record. The dashboard marks them *simulated*.

## Before you start

1. Sign in to the AWS console as a limited user, never as root, because the audience sees your screen. The user needs the AWS policy `CloudWatchReadOnlyAccess`, and permission for `lambda:InvokeFunction` on `crunch-live-widget`.
2. Open the dashboard. `terraform output supervisor_dashboard_url` prints its address. Set auto refresh to 10 seconds.
3. The first time, CloudWatch asks for permission to run the function that draws "Callers right now". Allow it.
4. If you plan to make real calls, sign in to Amazon Connect as an agent in a second window, and make one warm-up call. The first call after a quiet spell may start with a few seconds of silence.
5. Delete the cases your rehearsals opened: in the DynamoDB console, open the table `crunch-cases` and choose **Explore table items**. Otherwise they stay open for 30 days and show on the agent's screen.
6. Start the story:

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
| 2:30 | **Crunch Co.:** Crunch Co. recalls Blazin' Chili Lime. Lots 4417 and 4418 contain undeclared peanuts. Do not eat them. |  |
| 2:38 | Lucía Benítez calls. | The same thing in Spanish. It knows Lucía's number, so there is no language menu. |
| 2:40 | Maya Okafor calls. | A platinum customer asks about an order and learns it was recalled. She goes to the front of the recall line, gets angry, and is won back. |
| 3:00 | Diego Marín calls. | A Spanish-speaking caller says his daughter had an allergic reaction. This is the call that matters most, so the supervisor is alerted while he is still in line. |
| 4:03 | Alert: Someone may be sick: Diego Marín | The caller jumps to the top of the board, marked in red. |
| 4:04 | **Dashboard:** Diego told the assistant that his daughter reacted, so the supervisor knows before any agent has answered. |  |
| 4:10 | **Dashboard:** Recall calls are pouring in. The recall surge alarm turns red shortly after. |  |
| 4:10 | Priya Raman calls. | A gold customer asks for a person and waits seven seconds, while the recall line next to her is over a minute. |
| 4:26 | Alert: Possible illness reported: Diego Marín | The caller jumps to the top of the board, marked in red. |
| 4:36 | Sam Delacroix calls. | Sam's batch only has a wrong date, so callers with peanut batches go first. The wait is too long, and Sam hangs up unhappy. Not every call is saved, and this one goes to a supervisor to call back. |
| 4:44 | Alert: Upset caller: Maya Okafor (platinum VIP) | The caller moves up the board with an alert. |
| 4:50 | Alert: Upset caller: Diego Marín | The caller moves up the board with an alert. |
| 4:58 | **Supervisor:** The supervisor joins Diego's call to back up Mateo. |  |
| 5:03 | Alert: Caller asked for a manager or wants to leave: Maya Okafor (platinum VIP) | The caller moves up the board with an alert. |
| 5:40 | Nora Lindqvist calls. | The assistant tells a worried customer that their bag is not part of the recall, so they never join the line. |
| 6:00 | **Supervisor:** The supervisor moves Jordan and Lee from Orders and Support to Recall. |  |
| 7:20 | **Assistant:** A caller takes the offer of a callback and keeps their place in line. |  |
| 8:20 | Alert: Upset caller: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 8:30 | Alert: Upset caller: Unknown caller | The caller moves up the board with an alert. |
| 8:37 | Alert: Caller asked for a manager or wants to leave: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 10:16 | **Dashboard:** Sam's call ended badly, so it counts under Call back today. |  |
| 10:16 | Alert: Call ended with the caller still upset: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 11:30 | **Dashboard:** Nobody is waiting on the recall line. |  |
| 13:40 | **Crunch Co.:** Back to normal. The assistant is handling most calls again. |  |

By the end: 37 calls, 27 handled by agents, 6 by the assistant alone, 1 caller who left before reaching a queue, 2 callers who hung up waiting, 1 callback booked, 4 upset callers of whom 3 calmed down. The longest wait before an agent answered was 2:20.

## Goals against results

The results come from the scripted story above. They show how to read the goals, not how a real contact center would do.

| Goal | In the story |
| --- | --- |
| A sick caller reaches a person within 30 seconds | 6 seconds |
| 80% of calls in the recall line are answered within 2 minutes | 18 of 25 (72%) |
| Under 10% of them hang up waiting | 2 of 25 (8%) |
| The assistant resolves 60% of calls that aren't about the recall | 5 of 10 (50%) |
| The assistant resolves 30% of recall calls | 1 of 26 (4%) |
| 3 of 4 upset callers calm down | 3 of 4 |

## The calls, word for word

The assistant's lines are what it really says, checked by a test. To act a call out on a real phone, read the caller's lines and have someone signed in as the agent read theirs. The assistant leads the first part, so wait for each question before you answer. The exact order dates depend on the day.

To be greeted as one of these customers, add your own phone number to `terraform.tfvars` with the customer's ID, such as `C1002` for Diego, and run `terraform apply`:

```hcl
crunch_demo_callers = { "+1XXXXXXXXXX" = "C1002" }
```

Without that, the assistant treats you as a new caller, offers Spanish by keypad, and doesn't know your orders.

"Someone may be sick" fires as soon as the caller joins the line. The other alerts come from Contact Lens, which listens once an agent answers. Their words match its rules. Upset and calmer alerts depend on how Contact Lens scores the last minute, so sound like you mean it and allow up to a minute.

### Aiko Tanaka (English, C1006, order status)

The assistant answers an order question with no agent involved.

- 0:12 **Assistant:** Hi Aiko, thanks for calling Crunch Co.
- 0:16 **Assistant:** This call may be recorded to help us improve.
- 0:20 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 0:30 **Aiko:** Where's my order?
- 0:34 **Assistant:** Your order 20409 is on its way. It should arrive on [tomorrow's date]. Is there anything else I can help with?
- 0:48 **Aiko:** No, thanks.
- 0:51 **Assistant:** Thanks for calling Crunch Co.
- 0:54 **Assistant:** Thank you for calling Crunch Co. Goodbye.

### Lucía Benítez (Spanish, C1004, platinum VIP, order status)

The same thing in Spanish. It knows Lucía's number, so there is no language menu.

- 2:40 **Assistant:** Hola, Lucía. Gracias por llamar a Crunch Co. Uno de sus pedidos incluye Blazin' Chili Lime, que estamos retirando del mercado.
- 2:50 **Assistant:** Esta llamada puede ser grabada para ayudarnos a mejorar.
- 2:55 **Assistant:** ¿En qué le puedo ayudar hoy? Puede preguntar por un pedido, comprar productos, o decirme que llama por el retiro del producto.
- 3:07 **Lucía:** ¿Dónde está mi pedido?
- 3:11 **Assistant:** Su pedido 20419 está en reparto hoy. ¿Hay algo más en lo que le pueda ayudar?
- 3:21 **Lucía:** No, gracias.
- 3:24 **Assistant:** Gracias por llamar a Crunch Co.
- 3:27 **Assistant:** Gracias por llamar a Crunch Co. Hasta luego.

### Maya Okafor (English, C1001, platinum VIP, recall)

A platinum customer asks about an order and learns it was recalled. She goes to the front of the recall line, gets angry, and is won back.

- 2:42 **Assistant:** Hi Maya, thanks for calling Crunch Co. One of your orders includes Blazin' Chili Lime, which we are recalling.
- 2:52 **Assistant:** This call may be recorded to help us improve.
- 2:56 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 3:06 **Maya:** Where's my order?
- 3:10 **Assistant:** Your order 20418 is on hold because of our recall. It includes Blazin' Chili Lime from batch 4417, which we are recalling. The reason is: undeclared peanuts. Please do not eat it. Has anyone who ate it felt sick or had an allergic reaction?
- 3:32 **Maya:** No, nobody's sick.
- 3:36 **Assistant:** Batch 4417 is part of the recall. The reason is: undeclared peanuts. Please don't eat it, and keep it away from children and pets. I'm connecting you with our safety team now.
- 4:16 **Renee:** Hi Maya, this is Renee. I can see both of your orders from that batch.
- 4:26 **Maya:** I served these to two hundred people at a conference. This is completely unacceptable.
- 4:40 **Maya:** I'm furious. Nobody called me. I found out from your phone robot.
- 4:44 *Alert: Upset caller.*
- 4:59 **Maya:** I want to speak to a manager.
- 5:03 *Alert: Caller asked for a manager or wants to leave.*
- 5:18 **Renee:** You're right, we should have called you first. My supervisor can see this call, and I'm fixing it now.
- 5:50 **Renee:** Both orders are refunded in full, and I'm sending you a notice you can forward to your guests today.
- 6:30 **Maya:** Okay. That notice is exactly what I need.
- 6:48 **Maya:** Thank you, Renee. You've been really great about this.
- 6:52 *Alert: Caller has calmed down.*
- 8:15 *Alert: Call started badly and ended well.*

### Diego Marín (Spanish, C1002, recall)

A Spanish-speaking caller says his daughter had an allergic reaction. This is the call that matters most, so the supervisor is alerted while he is still in line.

- 3:02 **Assistant:** Hola, Diego. Gracias por llamar a Crunch Co. Uno de sus pedidos incluye Blazin' Chili Lime, que estamos retirando del mercado.
- 3:11 **Assistant:** Esta llamada puede ser grabada para ayudarnos a mejorar.
- 3:15 **Assistant:** ¿En qué le puedo ayudar hoy? Puede preguntar por un pedido, comprar productos, o decirme que llama por el retiro del producto.
- 3:26 **Diego:** Llamo por el retiro del producto.
- 3:30 **Assistant:** Primero, ¿alguien que las comió se ha sentido mal o ha tenido una reacción alérgica?
- 3:39 **Diego:** Sí, mi hija.
- 3:42 **Assistant:** Lo siento mucho. Si alguien tiene dificultad para respirar o se siente muy mal, cuelgue y llame al 911 ahora mismo. Si no, no cuelgue. Le comunico con nuestro equipo de seguridad.
- 4:03 *Alert: Someone may be sick.*
- 4:12 **Mateo:** Hola Diego, soy Mateo. Veo que su hija se sintió mal. ¿Cómo está?
- 4:22 **Diego:** Tuvo una reacción alérgica después de comerlas.
- 4:26 *Alert: Possible illness reported.*
- 4:32 **Mateo:** ¿Tiene dificultad para respirar? Si es así, cuelgue y llame al 911 ya.
- 4:44 **Diego:** Ya respira bien. Estamos con el doctor. Pero estoy muy enojado, la bolsa no dice nada de cacahuate.
- 4:50 *Alert: Upset caller.*
- 5:04 **Mateo:** Tiene toda la razón, y lo siento mucho. Su caso es urgente y mi supervisora está en la llamada.
- 5:50 **Mateo:** Le mando un correo con el número de lote para su doctor. Guarde la bolsa, por favor.
- 6:45 **Diego:** Bueno. Gracias por ayudarme tan rápido, de verdad.
- 6:50 *Alert: Caller has calmed down.*
- 8:30 *Alert: Call started badly and ended well.*

### Priya Raman (English, C1003, gold VIP, order status)

A gold customer asks for a person and waits seven seconds, while the recall line next to her is over a minute.

- 4:12 **Assistant:** Hi Priya, thanks for calling Crunch Co. One of your orders includes Blazin' Chili Lime, which we are recalling.
- 4:22 **Assistant:** This call may be recorded to help us improve.
- 4:26 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 4:36 **Priya:** Where's my order?
- 4:40 **Assistant:** Your order 20415 is delayed. We're sorry about that. The new date is [a date in 3 days]. Is there anything else I can help with?
- 4:53 **Priya:** I want to talk to a person.
- 4:57 **Assistant:** Okay, let me connect you with someone who can help.
- 5:18 **Omar:** Hi Priya. I'm sorry your Truffle Crunch is late.
- 5:28 **Priya:** It's fine. But the greeting said one of my orders was recalled. Is it safe?
- 5:42 **Omar:** That one is from lot 4423. The peanut problem isn't in that lot. The date printed on the bag is wrong, so don't go by it.
- 6:04 **Omar:** I can refund it or send you a new bag.
- 6:16 **Priya:** A new bag, please. Thanks for explaining.

### Sam Delacroix (English, C1007, gold VIP, recall)

Sam's batch only has a wrong date, so callers with peanut batches go first. The wait is too long, and Sam hangs up unhappy. Not every call is saved, and this one goes to a supervisor to call back.

- 4:38 **Assistant:** Hi Sam, thanks for calling Crunch Co. One of your orders includes Blazin' Chili Lime, which we are recalling.
- 4:47 **Assistant:** This call may be recorded to help us improve.
- 4:51 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 5:01 **Sam:** I'm calling about the recall.
- 5:05 **Assistant:** First, has anyone who ate them felt sick or had an allergic reaction?
- 5:11 **Sam:** No.
- 5:14 **Assistant:** Look for the word LOT on the back of the bag. What are the last four digits after it? You can say them or key them in.
- 5:25 **Sam:** 4423.
- 5:29 **Assistant:** Batch 4423 is part of the recall. The reason is: wrong best-by date on the bag. Don't rely on the date printed on the bag. We can refund or replace it. I've opened a case for you. The number is [a case number]. Is there anything else I can help with?
- 5:54 **Sam:** I want to talk to a person.
- 5:58 **Assistant:** Okay, let me connect you with someone who can help.
- 7:52 **Omar:** Hi Sam, sorry about the wait.
- 8:00 **Sam:** I've been a customer since 2020 and I sat on hold for this?
- 8:16 **Sam:** This is ridiculous. I'm so tired of it.
- 8:20 *Alert: Upset caller.*
- 8:34 **Sam:** Just cancel my subscription.
- 8:37 *Alert: Caller asked for a manager or wants to leave.*
- 9:00 **Omar:** I can do that. Before I do, may I refund the 36 bags?
- 9:22 **Sam:** Fine. Refund it and cancel it.
- 10:16 *Alert: Call ended with the caller still upset.*

### Nora Lindqvist (English, C1008, recall)

The assistant tells a worried customer that their bag is not part of the recall, so they never join the line.

- 5:42 **Assistant:** Hi Nora, thanks for calling Crunch Co.
- 5:46 **Assistant:** This call may be recorded to help us improve.
- 5:50 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 6:00 **Nora:** I'm calling about the recall.
- 6:04 **Assistant:** First, has anyone who ate them felt sick or had an allergic reaction?
- 6:10 **Nora:** No.
- 6:13 **Assistant:** Look for the word LOT on the back of the bag. What are the last four digits after it? You can say them or key them in.
- 6:23 **Nora:** 4501.
- 6:26 **Assistant:** I heard batch 4501. That batch is not part of the recall. If that's not the number on your bag, say check my batch number. Is there anything else I can help with?
- 6:42 **Nora:** No, thanks.
- 6:45 **Assistant:** Thanks for calling Crunch Co.
- 6:49 **Assistant:** Thank you for calling Crunch Co. Goodbye.

## What a full run costs in real calls

Acting out all 37 calls by phone would be about 110 call minutes. At AWS's list price of $0.038 a minute that is about $4.19, plus phone charges. Sending them as simulated calls costs less than a cent.
