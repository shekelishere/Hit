"""Hand-written stories and outlines that teach the model how a twist is built.

A small local model is poor at inventing plot logic and good at transferring it.
Each entry names a trick, shows it done once, and breaks it into beats. The
model invents a new subject, people and details for the beats, and
story.problems() rejects anything that copies the wording.
"""

EXEMPLARS = [
    {
        "trick": "A rule seems to honour some unseen guest, and the narrator seems to be a host. Other people's small silences show that the narrator is the unseen guest.",
        "truth": 'The narrator is dead. The daily custom is for the narrator, and nobody has told them.',
        "beats": [
            'The town makes room every day for a guest nobody mentions, in one fixed physical way.',
            'The rule everybody follows: never look at, or never speak about, the one it is for.',
            'The narrator remembers someone close asking about it, and how the narrator hushed them.',
            'A child or a stranger counts or names everyone present out loud, and the number is one fewer than it should be, or one person is skipped.',
            'Someone close to the narrator gives an official answer that leaves the narrator out.',
            'LAST LINE: people are now treating the narrator exactly the way the rule treats the guest.',
        ],
        "story": 'In this town, we set one extra plate at dinner. Every house, every night, since 1961. You never look at who sits down. You pass the salt if it is asked for. My wife once asked me why the food was always gone. I told her to eat. Last winter our son counted the people at the table out loud. Four, he said. My wife went very still. In the morning the school called, and she told them we had three at home. She has not set my place wrong in eleven years. Tonight I noticed that nobody at the table will look at me.',
    },
    {
        "trick": 'Someone does a guarding job at a time that makes no sense, and we assume it protects people from a place. It protects them from the dead, and the narrator finds out which side they are on by walking toward home.',
        "truth": 'The narrator died in that place on the date the other person stopped speaking to them, and does not know. The worker guards the town from its dead walking home.',
        "beats": [
            'A worker keeps doing a guarding job at a season or hour when there is nothing to guard.',
            'People thank the worker with small gifts and never say for what.',
            'Someone close to the narrator stopped speaking to them at a certain date, and the narrator thinks it was a quarrel.',
            'The narrator goes to the dangerous place alone to see what the worker watches, and something that should hurt or be cold does not.',
            'The narrator turns back toward home. The worker sees them and raises the alarm, and every house shuts itself up.',
            'LAST LINE: one plain statement of what the worker was never guarding against, so we understand it is the narrator.',
        ],
        "story": 'In this town, the lifeguard works all winter. The lake freezes in November, and Dale still climbs his chair at six every morning. People bring him soup. They thank him, and nobody says for what. My sister stopped talking to me the year I turned nineteen. So in January I walked across the ice alone, to ask him what he sees. It was warmer than I expected. I started home for supper. Dale stood up and blew his whistle. One by one, the porch lights went off. He was never guarding them from the lake.',
    },
    {
        "trick": "A service keeps visiting a place where there is nothing. The narrator finds an old record of what used to be there, and it is the narrator's own home.",
        "truth": 'The narrator and the family member died when their house was destroyed. The service stops for them every day, and the worker cannot see them.',
        "beats": [
            'A town service stops every day at a spot where there is nothing at all, at an exact time, for an exact number of seconds.',
            'The worker greets nobody, politely.',
            'The narrator moved here recently with one family member, and the worker has never once answered that family member.',
            'The narrator finds an old list or map showing what stood on that empty spot before it was destroyed.',
            "It is the narrator's own address. The narrator laughs it off and goes on with the daily routine.",
            "LAST LINE: what the spot must look like from the worker's side, which is empty.",
        ],
        "story": 'In this town, the school bus stops at an empty field. Every morning at 7:14 the doors open, wait eleven seconds, and close. The driver says good morning to nobody. We moved here in August. My daughter asked to sit up front, and he never answered her. In October I found the old route sheet at the library. There used to be a house on that field, before the fire. Number nine, Alder Lane. I laughed, because that is our address. I still walk her to the stop each morning. The doors open. Eleven seconds. From the bus, it must look like an empty field.',
    },
    {
        "trick": 'A warning arrives before the harm, and the narrator works hard to protect the person it names. One small detail of the warning, read late, says the narrator is the harm.',
        "truth": 'The narrator, trying to protect the person they love, is the one who makes them disappear.',
        "beats": [
            'The town receives a notice naming a person before anything happens to them, and it is always right.',
            'Neighbours respond with kindness to the family, before the event.',
            "The kindness arrives at the narrator's own door. The notice names someone the narrator loves.",
            'The narrator protects that person with three more and more controlling actions: hiding, locking, lying to others.',
            'The loved one goes quiet and stops asking to leave.',
            'LAST LINE: one short detail from the notice, read too late, showing the danger is the narrator.',
        ],
        "story": 'In this town, the missing posters go up first. They go up on Sunday, and by Friday somebody is gone. Nobody tears them down. Mrs. Hale bakes a pie for the family. In March there was a pie on my step. Cherry, still warm. I walked to the pharmacy to look. It was my husband, in his green coat. So I burned the coat. I hid the car keys. I nailed the back door shut and told his office he was sick. By Thursday he had stopped asking to leave. Tonight I finally read the small print. Last seen with his wife.',
    },
    {
        "trick": 'Locals are kind to newcomers and never say why. The details are all slightly off. Then somebody newer arrives, and the narrator passes the same kindness on.',
        "truth": 'Everyone who is given the free thing died on the road into town. The narrator died there too, on the night they arrived, and does not know.',
        "beats": [
            'A place in town gives newcomers something for free and never says why.',
            'The narrator arrived on a night of bad weather, at a dangerous road, and was treated kindly.',
            'Two everyday things have been slightly wrong ever since: food without heat, a wait that never ends.',
            'The narrator asks when they can leave, and is told soon, every time.',
            'A new person arrives, wet from weather that is not happening, and asks the narrator what they owe.',
            'LAST LINE: the narrator repeats to them the same kind sentence the narrator was told on the first night.',
        ],
        "story": 'In this town, the motel never charges for room six. I checked in during the storm in April. The clerk took my wet coat and did not ask for a card. At the diner they bring me coffee, and it is never hot. Nobody asks where I was driving. I asked the clerk when the bridge would open. Soon, she said. She said it all summer. Last night a man walked in with water running off his sleeves. It had not rained in weeks. He asked what he owed. The clerk looked at me, so I told him. Nothing at all. You must be tired.',
    },
    {
        "trick": 'A household rule looks cruel to a child. An outsider breaks it out of pity. The last line shows the child was never the one behind the door.',
        "truth": 'The thing shut in is not a child. It only sounds like one, so that somebody kind will let it out.',
        "beats": [
            'Every house keeps one thing shut in, and there is a gentle nightly routine for it that sounds like caring for a child.',
            'Visitors think it is cruel.',
            'One visitor who loves the narrator hears it and takes pity.',
            'In the night the narrator hears the visitor open it and speak sweetly to it.',
            'The sound stops. The narrator stays still and holds on to their own child.',
            'LAST LINE: a plain fact proving the child was never what was shut in.',
        ],
        "story": "In this town, one bedroom door locks from the outside. Every house has one. You slide the bolt at eight, and you read a story through the wood. Visitors think we are cruel. My sister stayed with us in June. She heard the crying and said he sounded so small. I told her to go back to sleep. At midnight I heard the bolt slide. I heard her say, come here, sweetheart. Then the crying stopped. I lay very still and held my son's hand under the blanket. Toby has always slept in our bed.",
    },
    {
        "trick": 'The whole town rehearses for a disaster with great care. The narrator finds a record with a date, and it already happened. The narrator goes back to their place anyway.',
        "truth": 'The disaster already happened and killed everyone. They lie down each week where they were found. The narrator now knows, and goes anyway.',
        "beats": [
            'The town rehearses for a disaster at the same time every week, and everyone has one exact place to be.',
            'The narrator names their own place and one odd, strict rule about it.',
            'A newcomer asks an obvious question about it and nobody answers.',
            'The narrator finds an old record with a map or a list, and their own place is marked on it.',
            'The narrator checks the date. It is long past, and it matches the day of the rehearsals.',
            'LAST LINE: the narrator hurries to take their place on time anyway.',
        ],
        "story": 'In this town, we practise the flood every Tuesday. The siren goes at 4:10. Everyone walks to their own spot and lies down. Mine is the library stairs. You cannot swap, even if it is cold. A new teacher asked why nobody walks uphill. Nobody answered her. Last week I found a newspaper in the library basement, stiff with old water. It had a map of the town covered in small crosses. There was one on the stairs. I read the date twice. It was a Tuesday. Then I looked at the clock. I still had a minute to reach my cross.',
    },
    {
        "trick": "One figure in the town's records never changes, and the narrator goes looking for them. The person the narrator asks is gentle, because they have had this conversation before.",
        "truth": 'The narrator is the unchanging figure. They died long ago and keep forgetting, and the old worker has explained it gently many times.',
        "beats": [
            "One unchanging figure appears in the town's records, decade after decade, and people leave room for them.",
            'Nobody remembers the name, and they are sorry about it.',
            'The narrator decides to find out, and searches through an exact number of records.',
            'The narrator asks the oldest worker there, who stops working and is gentle.',
            'The worker asks the narrator a simple question about when they last did something ordinary, and the narrator has an excuse ready.',
            'LAST LINE: the worker kindly sends the narrator back to the exact spot the figure always occupies.',
        ],
        "story": 'In this town, the same boy is in every class photo. Back row, far left, grey sweater. 1974, 1988, 2003. The teachers leave a gap for him. Nobody remembers his name, and they are sorry about it. I decided to find him. I went through forty one yearbooks in the basement. Then I asked Mr. Lowe, the janitor, who has been here the longest. He put down his mop. He asked me when I had last gone home. I told him I was waiting until after the photo. He fixed my collar and sent me to the back row.',
    },
    {
        "trick": 'Everyone ignores something that comes every night. One evening the narrator ends up on the wrong side of it, does the most natural thing in the world, and is ignored too.',
        "truth": 'The narrator died that evening in the risky place. The thing that comes every night is the dead trying to get home, and now the narrator is one of them.',
        "beats": [
            'Everyone ignores something that comes at the same hour every night, going from house to house.',
            "Someone in the narrator's home reacts with grief, not fear, and still does nothing.",
            'One evening the narrator stays too long somewhere risky, near water or a road, and comes home after that hour.',
            'The narrator does the natural thing to get in, gently, so as not to scare anyone. It is the same thing that comes every night.',
            'The family turns away. The narrator tries every house on the street.',
            'LAST LINE: the narrator innocently plans to try again tomorrow, at that same hour.',
        ],
        "story": 'In this town, nobody answers a knock after nine. It comes every night, three soft knocks, door by door. My mother turns the radio up. Sometimes she cries, but she never gets out of her chair. Last night I stayed too long at the river and lost my key. It was ten past nine when I got home. The kitchen light was on. I knocked three times, softly, so I would not scare her. The radio got louder. I tried the Millers. I tried every house on our street. Tomorrow I will try again, a little after nine.',
    },
    {
        "trick": "The town quietly replaces something so that nobody gets upset, and the narrator helps. A record shows the narrator's own job, name and house have been handed on the same way.",
        "truth": 'The narrator is replaced too, again and again, by someone given the same name and told the same story.',
        "beats": [
            'Something loved in town has lasted far longer than it possibly could, and everyone greets it as the same one.',
            'The town quietly replaces it when it ends, because it is kinder.',
            'This year the narrator does a small careful part of the replacing, and is praised for being good at it.',
            'The narrator asks who did it before, and is told: you did.',
            'The narrator is shown the signed records, going back longer than a lifetime.',
            "LAST LINE: the same name as the narrator's every time, and a different handwriting or face for each.",
        ],
        "story": 'In this town, the same dog has lived for sixty years. Biscuit, brown, one white foot. He sleeps outside the bank. When he dies, the mayor drives out at night and finds another one. It is kinder for the children. This spring it was my turn to paint the foot. The mayor said I had a steady hand. I asked him who did it before me. He said, you did. He opened the drawer and showed me the receipts, all the way back to 1965. I signed for every dog. Same name, same address, and eleven different handwritings.',
    },
    {
        "trick": 'The narrator is paid to stand in for somebody who never comes. It is easy work until someone asks the narrator a simple question about themselves, and there is no answer.',
        "truth": 'The narrator was taken as a small child to be that person, and has no other name.',
        "beats": [
            'The town holds a yearly celebration for a person nobody has ever met, and says the full name.',
            "The narrator is paid an exact small sum to take that person's place, and has done so since childhood.",
            'It is easy work, and one detail of it always fits the narrator perfectly.',
            'This year the narrator asks for one small thing under their own name instead.',
            'Someone stops what they are doing and gently asks the narrator what that name is.',
            'LAST LINE: time has passed and the narrator is still trying to answer.',
        ],
        "story": 'In this town, we hold a birthday party for a girl nobody has met. Every third of May, for Anna Reed. There is a cake, and the band plays. They pay me forty dollars to sit in her chair and blow out the candles. I have done it since I was small. This year there were nineteen candles, and I had just turned nineteen. So I asked the baker to write my name on the cake, for once. She put down the icing. She asked me, very gently, what it was. That was in May. I am still thinking.',
    },
    {
        "trick": 'A ritual lets people speak to the dead, with one rule: never let them know. The narrator has done it many times. Then a call comes in, and the other person is the one keeping the rule.',
        "truth": 'The narrator is the one who died. The living relative is making the contact and keeping the rule.',
        "beats": [
            "The town's dead get one short, ordinary contact with their family, at a fixed time and place.",
            'The family must follow one rule: never let them know. They use the same reassuring sentence every time.',
            'Two quick examples of what the dead ask about: small household things.',
            "Then the narrator's own husband, wife or child makes contact, and talks about ordinary plans.",
            'The narrator follows the rule. There is a long pause.',
            'LAST LINE: the other one says the same reassuring sentence back, so it is the narrator who does not know.',
        ],
        "story": 'In this town, the dead get one phone call. The box by the church rings at noon, and the family answers. You have one minute. You must never tell them what happened. My brother asked about his truck. My aunt asked who was feeding the cat. You say everything is fine, and you say see you soon. On Monday it rang, and it was my wife. She said the car was fixed, and dinner was at seven. I told her it was good to hear her voice. She waited a long time. Then she said, see you soon, exactly how we practised it.',
    },
]
