"""Everything CrunchAssistant says that does not come from a slot prompt."""

MESSAGES = {
    "en": {
        "anything_else": "Is there anything else I can help with?",
        "rephrase": "Sorry, I didn't get that. You can say things like, where's my order, I want to order chips, or I'm calling about the recall.",
        "rephrase_again": "I'm still not getting it. In a few words, is this about an order, the recall, or something else?",
        "give_up": "Let me get someone who can help.",
        "transfer": "Okay, let me connect you with someone who can help.",
        "transfer_upset": "I'm sorry this has been frustrating. Let me get a person to take it from here.",
        "transfer_error": "Sorry, I'm having trouble looking that up. Let me connect you with someone.",
        "order_not_understood": "Sorry, I couldn't catch that number. Let me get someone who can look it up.",
        "order_retry": "Let's try once more. What are the five digits after C R?",
        "flavor_recalled": "Blazin' Chili Lime is off the shelves because of the recall. We do have sea salt, ranch, truffle, and maple pecan. Which would you like?",
        "new_order": "Great, {quantity} bags of {flavor}. Let me connect you with someone to finish the order.",
        "recall_pivot": "Has anyone who ate it felt sick or had an allergic reaction?",
        "recall_sick": "I'm sorry to hear that. If anyone is having trouble breathing or feels very ill, hang up and call 9 1 1 now. Otherwise, stay on the line. I'm connecting you with our safety team.",
        "recall_unsure": "Let's be careful. If anyone starts to feel very ill, hang up and call 9 1 1. I'm connecting you with our safety team now.",
        "recall_high": "Batch {digits} is part of the recall. The reason is: {reason}. Please don't eat it, and keep it away from children and pets.",
        "recall_moderate": "Batch {digits} is part of the recall. The reason is: {reason}. Don't rely on the date printed on the bag. We can refund or replace it.",
        "recall_unknown_batch": "That's okay. Until you can check the number, please treat the bag as recalled and don't eat it.",
        "recall_clear": "I heard batch {digits}. That batch is not part of the recall. If that's not the number on your bag, say check my batch number.",
        "home_warning": "This is important. Your order {order} has {product} from batch {digits}, which we are recalling. Please don't eat it, because it contains {reason}. Has anyone who ate it felt sick or had an allergic reaction?",
        "offer_person": "It covers your refund and replacement. Would you like to talk to a person now?",
        "recall_transfer": "I'm connecting you with our safety team now.",
        "goodbye": "Thanks for calling Crunch Co.",
    },
    "es": {
        "anything_else": "¿Hay algo más en lo que le pueda ayudar?",
        "rephrase": "Disculpe, no le entendí. Puede decir, por ejemplo, dónde está mi pedido, quiero pedir papitas, o llamo por el retiro del producto.",
        "rephrase_again": "Todavía no le entiendo. En pocas palabras, ¿llama por un pedido, por el retiro del producto, o por otra cosa?",
        "give_up": "Le voy a comunicar con alguien que le pueda ayudar.",
        "transfer": "Muy bien, le comunico con alguien que le pueda ayudar.",
        "transfer_upset": "Lamento las molestias. Le comunico con una persona para que le atienda.",
        "transfer_error": "Disculpe, tengo problemas para buscar esa información. Le comunico con alguien.",
        "order_not_understood": "Disculpe, no pude entender el número. Le comunico con alguien que lo pueda buscar.",
        "order_retry": "Intentemos una vez más. ¿Cuáles son los cinco dígitos después de C R?",
        "flavor_recalled": "El sabor chile limón no está a la venta por el retiro del producto. Tenemos sal de mar, ranch, trufa, y maple con nuez. ¿Cuál le gustaría?",
        "new_order": "Perfecto, {quantity} bolsas de {flavor}. Le comunico con alguien para terminar el pedido.",
        "recall_pivot": "¿Alguien que lo comió se ha sentido mal o ha tenido una reacción alérgica?",
        "recall_sick": "Lo siento mucho. Si alguien tiene dificultad para respirar o se siente muy mal, cuelgue y llame al 9 1 1 ahora mismo. Si no, no cuelgue. Le comunico con nuestro equipo de seguridad.",
        "recall_unsure": "Vamos a tener cuidado. Si alguien empieza a sentirse muy mal, cuelgue y llame al 9 1 1. Le comunico ahora con nuestro equipo de seguridad.",
        "recall_high": "El lote {digits} es parte del retiro. El motivo es: {reason}. Por favor, no lo coma, y guárdelo lejos de los niños y las mascotas.",
        "recall_moderate": "El lote {digits} es parte del retiro. El motivo es: {reason}. No se guíe por la fecha impresa en la bolsa. Podemos darle un reembolso o un reemplazo.",
        "recall_unknown_batch": "No se preocupe. Hasta que pueda revisar el número, trate la bolsa como retirada y no la coma.",
        "recall_clear": "Escuché el lote {digits}. Ese lote no es parte del retiro. Si ese no es el número de su bolsa, diga revisar mi número de lote.",
        "home_warning": "Esto es importante. Su pedido {order} incluye {product} del lote {digits}, que estamos retirando del mercado. Por favor, no lo coma, porque contiene {reason}. ¿Alguien que lo comió se ha sentido mal o ha tenido una reacción alérgica?",
        "offer_person": "Incluye su reembolso y su reemplazo. ¿Quiere hablar con una persona ahora?",
        "recall_transfer": "Le comunico ahora con nuestro equipo de seguridad.",
        "goodbye": "Gracias por llamar a Crunch Co.",
    },
}

FLAVORS_ES = {
    "Blazin Chili Lime": "chile limón",
    "Sea Salt Crunch": "sal de mar",
    "Ranch Crunch": "ranch",
    "Truffle Crunch": "trufa",
    "Maple Pecan Crunch": "maple con nuez",
}


def say(language, key, **values):
    return MESSAGES[language][key].format(**values)


def flavor_name(language, flavor):
    return FLAVORS_ES.get(flavor, flavor) if language == "es" else flavor
