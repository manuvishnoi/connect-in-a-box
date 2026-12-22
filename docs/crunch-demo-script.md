# Presenter's script: the Blazin' Chili Lime recall

<!-- Written by demo/recall-surge/play.py from story.json. Edit story.json, then run: python3 demo/recall-surge/play.py script docs/crunch-demo-script.md -->

A snack recall floods the phone line. In 14 minutes the audience sees the surge build, an allergic reaction reach a supervisor in seconds, and the line come back under control. Every caller is made up.

**The message:** on the worst day of the year, the sickest caller gets help first, and the assistant takes the routine calls.

1. Before the surge, call in on a real phone as Aiko. The assistant answers an order question with no agent.
2. Start the simulated surge. Recall calls pile up and the alarm turns red.
3. Diego's daughter is sick. He has no VIP status, and he is answered ahead of Maya, a platinum customer.
4. Sam wants to cancel, stays upset, and counts under "Call back today".
5. Close on the goals and results below. The next step, which isn't built, is to call affected customers before they call you.

## Two ways to run it

| | Simulated calls | Real calls |
| --- | --- | --- |
| What it shows | The full surge, with every alert, on the live dashboard | One or two callers, from greeting to agent |
| What you need | An AWS sign-in on this computer | A phone, and someone signed in as an agent |
| What it proves | Alerts, dashboard, metrics, and the recall surge alarm | The voice assistant, routing, recording, and Contact Lens |

Use both: make the real call first, then start the simulated surge.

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
| 2:38 | Lucía Benítez calls. | She asks about an order, and the assistant warns her in Spanish about a different one with peanuts. Nobody is sick and her refund case is open, so she doesn't need an agent. |
| 2:54 | Maya Okafor calls. | A platinum customer learns that her order was recalled and asks for a person. She waits behind a sick caller, gets angry, and is won back. |
| 3:15 | Diego Marín calls. | A Spanish-speaking caller says his daughter had an allergic reaction. He has no VIP status, but this is the call that matters most: the supervisor is alerted while he is in line, and he is answered first. |
| 4:15 | **Dashboard:** Recall calls are pouring in. The recall surge alarm turns red shortly after. |  |
| 4:23 | Alert: Someone may be sick: Diego Marín | The caller jumps to the top of the board, marked in red. |
| 4:24 | **Dashboard:** Diego told the assistant that his daughter reacted, so the supervisor knows before any agent has answered. |  |
| 4:40 | **Routing:** Mateo's next call is Diego. Maya is a platinum customer, but a sick caller goes first. |  |
| 4:56 | Alert: Possible illness reported: Diego Marín | The caller jumps to the top of the board, marked in red. |
| 5:03 | Sam Delacroix calls. | A gold customer wants to cancel. The recall comes first, so Sam waits, and stays upset to the end. Not every call is saved, and this one counts under Call back today. |
| 5:20 | Alert: Upset caller: Diego Marín | The caller moves up the board with an alert. |
| 5:28 | **Supervisor:** The supervisor joins Diego's call to back up Mateo. |  |
| 5:40 | Nora Lindqvist calls. | The assistant tells a worried customer that their bag is not part of the recall, so they never join the line. |
| 6:00 | **Supervisor:** The supervisor calls in two more agents, Jordan and Lee. |  |
| 6:00 | Alert: Upset caller: Maya Okafor (platinum VIP) | The caller moves up the board with an alert. |
| 6:18 | **Routing:** A caller takes the offer of a callback and keeps their place in line. |  |
| 6:19 | Alert: Caller asked for a manager or wants to leave: Maya Okafor (platinum VIP) | The caller moves up the board with an alert. |
| 6:42 | Alert: Upset caller: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 7:02 | Alert: Caller asked for a manager or wants to leave: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 7:58 | Alert: Upset caller: Unknown caller | The caller moves up the board with an alert. |
| 8:39 | **Dashboard:** Sam's call ended badly, so it counts under Call back today. |  |
| 8:39 | Alert: Call ended with the caller still upset: Sam Delacroix (gold VIP) | The caller moves up the board with an alert. |
| 9:20 | **Dashboard:** Nobody is waiting on the recall line. |  |
| 11:05 | Priya Raman calls. | A gold customer asks for a person and waits six seconds. The recall line is clear, so everyone is answered quickly again. |
| 13:40 | **Crunch Co.:** Back to normal. The assistant is handling most calls again. |  |

By the end: 38 calls, 20 handled by agents, 15 by the assistant alone, 1 caller who left before reaching a queue, 1 who hung up waiting, 1 callback booked, 4 upset callers of whom 3 calmed down. The longest wait before an agent answered was 2:09.

## Goals against results

The results come from the scripted story above. They show how to read the goals, not how a real contact center would do.

| Goal | In the story |
| --- | --- |
| A sick caller reaches a person within 30 seconds | 16 seconds |
| 80% of calls in the recall line are answered within 2 minutes | 15 of 18 (83%) |
| Under 10% of them hang up waiting | 1 of 18 (6%) |
| The assistant resolves 60% of calls that aren't about the recall | 5 of 9 (56%) |
| The assistant resolves 30% of recall calls | 10 of 28 (36%) |
| 3 of 4 upset callers calm down | 3 of 4 |

## The calls, word for word

The assistant's lines are what it really says, checked by a test. To act a call out on a real phone, read the caller's lines and have someone signed in as the agent read theirs. The assistant leads the first part, so wait for each question before you answer. The exact order dates depend on the day.

To be greeted as one of these customers, add your own phone number to `terraform.tfvars` with the customer's ID, such as `C1006` for Aiko or `C1002` for Diego, and run `terraform apply`:

```hcl
crunch_demo_callers = { "+1XXXXXXXXXX" = "C1006" }
```

Without that, the assistant treats you as a new caller, offers Spanish by keypad, and doesn't know your orders.

"Someone may be sick" fires as soon as the caller joins the line. The other alerts come from Contact Lens, which checks what callers say. Their words match its rules. Upset and calmer alerts depend on how Contact Lens scores the last minute, so sound like you mean it and allow up to a minute.

### Aiko Tanaka (English, C1006, order status)

The assistant answers an order question with no agent involved.

- 0:12 **Assistant:** Hi Aiko, thanks for calling Crunch Co.
- 0:16 **Assistant:** This call may be recorded to help us improve.
- 0:20 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 0:30 **Aiko:** Where's my order?
- 0:34 **Assistant:** Your order 20409 is on its way. It should arrive on [tomorrow's date]. Is there anything else I can help with?
- 0:48 **Aiko:** No, thanks.
- 0:51 **Assistant:** Thanks for calling Crunch Co.
- 0:54 **Assistant:** Goodbye.

### Lucía Benítez (Spanish, C1004, platinum VIP, recall)

She asks about an order, and the assistant warns her in Spanish about a different one with peanuts. Nobody is sick and her refund case is open, so she doesn't need an agent.

- 2:40 **Assistant:** Hola, Lucía. Gracias por llamar a Crunch Co. Uno de sus pedidos incluye Blazin' Chili Lime, que estamos retirando del mercado. Por favor, no lo coma, porque contiene cacahuates no declarados.
- 2:54 **Assistant:** Esta llamada puede ser grabada para ayudarnos a mejorar.
- 2:58 **Assistant:** ¿En qué le puedo ayudar hoy? Puede preguntar por un pedido, comprar productos, o decirme que llama por el retiro del producto.
- 3:08 **Lucía:** ¿Dónde está mi pedido?
- 3:12 **Assistant:** Su pedido 20419 está en reparto hoy. Esto es importante. Su pedido 20398 incluye Blazin' Chili Lime del lote 4418, que estamos retirando del mercado. Por favor, no lo coma, porque contiene cacahuates no declarados. ¿Alguien que lo comió se ha sentido mal o ha tenido una reacción alérgica?
- 3:37 **Lucía:** No, nadie.
- 3:40 **Assistant:** El lote 4418 es parte del retiro. El motivo es: cacahuates no declarados. Por favor, no lo coma, y guárdelo lejos de los niños y las mascotas. Abrí un caso para usted. El número es [a case number]. Incluye su reembolso y su reemplazo. ¿Quiere hablar con una persona ahora?
- 4:03 **Lucía:** No, gracias.
- 4:06 **Assistant:** Gracias por llamar a Crunch Co.
- 4:09 **Assistant:** Hasta luego.

### Maya Okafor (English, C1001, platinum VIP, recall)

A platinum customer learns that her order was recalled and asks for a person. She waits behind a sick caller, gets angry, and is won back.

- 2:56 **Assistant:** Hi Maya, thanks for calling Crunch Co. One of your orders includes Blazin' Chili Lime, which we are recalling. Please do not eat it, because it contains undeclared peanuts.
- 3:09 **Assistant:** This call may be recorded to help us improve.
- 3:13 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 3:22 **Maya:** Where's my order?
- 3:25 **Assistant:** Your order 20418 is on hold because of our recall. It includes Blazin' Chili Lime from batch 4417, which we are recalling. The reason is: undeclared peanuts. Please do not eat it. Has anyone who ate it felt sick or had an allergic reaction?
- 3:44 **Maya:** No, nobody's sick.
- 3:48 **Assistant:** Batch 4417 is part of the recall. The reason is: undeclared peanuts. Please don't eat it, and keep it away from children and pets. I've opened a case for you. The number is [a case number]. It covers your refund and replacement. Would you like to talk to a person now?
- 4:09 **Maya:** I want to talk to a person.
- 4:13 **Assistant:** Okay, let me connect you with someone who can help.
- 5:32 **Renee:** Hi Maya, this is Renee. I can see both of your orders from that batch.
- 5:42 **Maya:** I served these to two hundred people at a conference. This is completely unacceptable.
- 5:56 **Maya:** I'm furious. Nobody called me. I found out from your phone robot.
- 6:00 *Alert: Upset caller.*
- 6:15 **Maya:** I want to speak to a manager.
- 6:19 *Alert: Caller asked for a manager or wants to leave.*
- 6:34 **Renee:** You're right, we should have called you first. My supervisor can see this call, and I'm fixing it now.
- 7:06 **Renee:** Both orders are refunded in full, and I'm sending you a notice you can forward to your guests today.
- 7:46 **Maya:** Okay. That notice is exactly what I need.
- 8:04 **Maya:** Thank you, Renee. You've been really great about this.
- 8:08 *Alert: Caller has calmed down.*
- 9:31 *Alert: Call started badly and ended well.*

### Diego Marín (Spanish, C1002, recall)

A Spanish-speaking caller says his daughter had an allergic reaction. He has no VIP status, but this is the call that matters most: the supervisor is alerted while he is in line, and he is answered first.

- 3:17 **Assistant:** Hola, Diego. Gracias por llamar a Crunch Co. Uno de sus pedidos incluye Blazin' Chili Lime, que estamos retirando del mercado. Por favor, no lo coma, porque contiene cacahuates no declarados.
- 3:31 **Assistant:** Esta llamada puede ser grabada para ayudarnos a mejorar.
- 3:35 **Assistant:** ¿En qué le puedo ayudar hoy? Puede preguntar por un pedido, comprar productos, o decirme que llama por el retiro del producto.
- 3:45 **Diego:** Llamo por el retiro del producto.
- 3:49 **Assistant:** Primero, ¿alguien que las comió se ha sentido mal o ha tenido una reacción alérgica?
- 3:58 **Diego:** Sí, mi hija.
- 4:01 **Assistant:** Lo siento mucho. Si alguien tiene dificultad para respirar o se siente muy mal, cuelgue y llame al 911 ahora mismo. Si no, no cuelgue. Le comunico con nuestro equipo de seguridad.
- 4:23 *Alert: Someone may be sick.*
- 4:42 **Mateo:** Hola Diego, soy Mateo. Veo que su hija se sintió mal. ¿Cómo está?
- 4:52 **Diego:** Tuvo una reacción alérgica después de comerlas.
- 4:56 *Alert: Possible illness reported.*
- 5:02 **Mateo:** ¿Tiene dificultad para respirar? Si es así, cuelgue y llame al 911 ya.
- 5:14 **Diego:** Ya respira bien. Estamos con el doctor. Pero estoy muy enojado, la bolsa no dice nada de cacahuate.
- 5:20 *Alert: Upset caller.*
- 5:34 **Mateo:** Tiene toda la razón, y lo siento mucho. Su caso es urgente y mi supervisora está en la llamada.
- 6:20 **Mateo:** Le mando un correo con el número de lote para su doctor. Guarde la bolsa, por favor.
- 7:15 **Diego:** Bueno. Gracias por ayudarme tan rápido, de verdad.
- 7:20 *Alert: Caller has calmed down.*
- 9:00 *Alert: Call started badly and ended well.*

### Sam Delacroix (English, C1007, gold VIP, support)

A gold customer wants to cancel. The recall comes first, so Sam waits, and stays upset to the end. Not every call is saved, and this one counts under Call back today.

- 5:05 **Assistant:** Hi Sam, thanks for calling Crunch Co. One of your orders includes Blazin' Chili Lime, which we are recalling.
- 5:14 **Assistant:** This call may be recorded to help us improve.
- 5:18 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 5:28 **Sam:** I want to cancel my subscription.
- 5:33 **Assistant:** Okay, let me connect you with someone who can help.
- 6:15 **Omar:** Hi Sam. I see you want to cancel. What went wrong?
- 6:23 **Sam:** My chips are recalled and I had to find out from your greeting. This is ridiculous.
- 6:38 **Omar:** I'm sorry. Yours are from lot 4423, so the peanut problem isn't in them. The date printed on the bag is wrong, so don't go by it.
- 6:42 *Alert: Upset caller.*
- 6:58 **Sam:** I'm so tired of this. Just cancel my subscription.
- 7:02 *Alert: Caller asked for a manager or wants to leave.*
- 7:14 **Omar:** I can do that. Before I do, may I refund the 36 bags?
- 7:32 **Sam:** Fine. Refund it and cancel it.
- 8:39 *Alert: Call ended with the caller still upset.*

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
- 6:49 **Assistant:** Goodbye.

### Priya Raman (English, C1003, gold VIP, order status)

A gold customer asks for a person and waits six seconds. The recall line is clear, so everyone is answered quickly again.

- 11:07 **Assistant:** Hi Priya, thanks for calling Crunch Co. One of your orders includes Blazin' Chili Lime, which we are recalling.
- 11:16 **Assistant:** This call may be recorded to help us improve.
- 11:20 **Assistant:** How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall.
- 11:30 **Priya:** Where's my order?
- 11:34 **Assistant:** Your order 20415 is delayed. We're sorry about that. The new date is [a date in 3 days]. Is there anything else I can help with?
- 11:46 **Priya:** I want to talk to a person.
- 11:50 **Assistant:** Okay, let me connect you with someone who can help.
- 12:06 **Omar:** Hi Priya. I'm sorry your Truffle Crunch is late.
- 12:16 **Priya:** It's fine. But the greeting said one of my orders was recalled. Is it safe?
- 12:30 **Omar:** That one is from lot 4423. The peanut problem isn't in that lot. The date printed on the bag is wrong, so don't go by it.
- 12:52 **Omar:** I can refund it or send you a new bag.
- 13:04 **Priya:** A new bag, please. Thanks for explaining.

## What a full run costs in real calls

Acting out all 38 calls by phone would be about 96 call minutes. At AWS's list price of $0.038 a minute that is about $3.63, plus phone charges. Sending them as simulated calls costs less than a cent.
