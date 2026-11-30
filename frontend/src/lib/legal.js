// Terms of Service + Privacy Policy text, and the one place the version people accept is defined.
//
// LEGAL_VERSION must match LEGAL_VERSION in backend/routes/_common.py -- the server stamps that value
// onto every new account ("accepted version X on date Y"). Bump BOTH when either document changes in a
// way people should re-accept.
//
// NOTE: this is an INTERIM, plain-language draft for the early-testing period. It is a plain-language starting draft written for a Canadian (Ontario) community platform. It is
// not legal advice -- have a lawyer review it, and set REACT_APP_LEGAL_EMAIL / REACT_APP_LEGAL_ENTITY (build
// variables) to your real contact address and operating entity before launch.
export const LEGAL_VERSION = "2026-11-30-interim-3";
export const LEGAL_EFFECTIVE = "November 30, 2026";
export const LEGAL_EMAIL = process.env.REACT_APP_LEGAL_EMAIL || "privacy@pathwai.app";
export const LEGAL_ENTITY = process.env.REACT_APP_LEGAL_ENTITY || "Pathwai";

export const TERMS = {
  title: "Terms of Service",
  intro: `These Terms govern your use of ${LEGAL_ENTITY}'s website and apps ("Pathwai", "we", "us"). By creating an account or using Pathwai you agree to them. If you don't agree, please don't create an account.\n\nThese are interim Terms for Pathwai's early-testing period. We will replace them with fuller Terms and tell you when we do.`,
  sections: [
    ["Who can use Pathwai", [
      "You must be at least 13 years old. If a community you want to join sets a higher minimum age, you must meet it. If you are under the age of majority where you live, you confirm a parent or guardian is aware you are using Pathwai and agrees to these Terms.",
      "You agree to give accurate information and to keep it up to date.",
    ]],
    ["Early access", [
      "Pathwai is in early testing. Features can change, move or be switched off without notice, and some are marked \"coming soon\" or \"under construction\" (for example parts of the AI guide). You may find mistakes. Please tell us when you do.",
      "We may limit the number of people testing, reset or remove test data, or pause the service while we improve it.",
    ]],
    ["Program information is guidance, not advice", [
      "Pathwai helps founders in Canada find programs, funding, events and other support. The details come from public sources and from the programs' own pages, some of them read automatically. Deadlines, who can apply, amounts and whether a program is open can change at any time, and we can get things wrong or be out of date.",
      "A label such as \"Good match\" only means our tool did not find a rule that rules you out. It does not mean you qualify, will be accepted, or will receive money. Before you apply or rely on anything, check the program's own official page and confirm the details with the program.",
      "We do not run, sponsor or speak for the programs listed, and a listing is not an endorsement. Nothing on Pathwai is legal, financial, tax, immigration or investment advice. Talk to a qualified professional about your own situation.",
    ]],
    ["Your account", [
      "One Pathwai account lets you apply to and belong to many communities. Keep your password private and tell us right away if you think someone else has used your account. You are responsible for what happens under your account.",
      "Your profile answers (for example your stage, sector, province and, only if you choose to give them, your gender or group) are used to show you programs. Give only what you are comfortable sharing. You can change or remove your answers at any time.",
      "Signing in with Google or Apple lets us confirm your email address; we don't receive your Google or Apple password.",
    ]],
    ["Communities and approval", [
      "Pathwai is a platform: each community is created and run by its own organizers (\"community admins\"). Joining a community requires an admin's approval, and admins can decline, remove or restrict members at their discretion under their own rules.",
      "Events, memberships, payments, messages and other offerings inside a community are between you and that community. Pathwai is not the organizer or seller, and is not responsible for events, advice or promises made by communities or other members.",
    ]],
    ["What you post", [
      "You keep ownership of the profile information, photos, messages and other content you post (\"Your Content\"). You give us a limited licence to host, store, display and transmit it as needed to run Pathwai and to show it to the people you choose, according to your visibility settings and the community you are in.",
      "You promise you have the right to post it, and that it doesn't break the law or anyone else's rights.",
    ]],
    ["Be decent", [
      "Don't harass, threaten, impersonate or discriminate against anyone; don't post unlawful, hateful, sexually explicit or deceptive content; don't send spam or scrape member information; don't try to break, probe or overload the service or access accounts or data that aren't yours; and don't use Pathwai to sell or promote anything without the community's permission.",
      "You can report a message or person to us or to a community admin. We may remove content or suspend accounts that break these rules or put others at risk.",
    ]],
    ["If you run a community", [
      "Community admins are responsible for their community: for how they use members' information, for the accuracy of their events and prices, and for obeying laws that apply to them, including Canada's Anti-Spam Legislation (CASL) and privacy laws when they send emails or text messages. Only message people who have agreed to receive messages, and honour opt-outs (for example a STOP reply to a text).",
      "If you connect third-party tools (such as Stripe for payments, or Instagram and TikTok for your reports), you remain responsible for your accounts with them and for their terms. If you send texts or email through Pathwai, you are responsible for what you send and for having permission to send it.",
    ]],
    ["Payments", [
      "Membership dues and event tickets are paid to the community through our payment partner (Stripe). We do not see or store full card numbers. Prices, taxes and refund rules are set by the community, so contact the community about refunds.",
    ]],
    ["Third-party services", [
      "Pathwai may link to or work with services we don't control (for example Luma, Typeform, Google Forms). Their own terms and privacy practices apply when you use them.",
    ]],
    ["Ending your account", [
      "You can stop using Pathwai at any time and ask us to delete your account (see the Privacy Policy). You can delete your account yourself in Settings. We may suspend or end access if you break these Terms, if required by law, or if we stop offering the service. Sections that by their nature should continue (for example disclaimers and limits of liability) survive.",
    ]],
    ["Disclaimers", [
      "Pathwai is provided \"as is\" and \"as available\", and during early testing it is more likely to have errors, gaps and downtime. We work to keep it reliable and secure but don't promise it will always be uninterrupted, accurate, complete or error-free, or that any program information is current. We aren't responsible for the conduct of members or communities, or for in-person events you attend.",
    ]],
    ["Limit of liability", [
      "To the fullest extent permitted by law, we are not liable for indirect, incidental or consequential losses, or for loss of data, profits or goodwill, arising from your use of Pathwai. Our total liability for any claim is limited to the greater of CAD $100 or the amount you paid us (if any) in the 12 months before the claim. Nothing here limits liability that cannot be limited by law, including your statutory consumer rights.",
    ]],
    ["Governing law", [
      "These Terms are governed by the laws of the Province of Ontario and the federal laws of Canada that apply there. Disputes will be decided by the courts located in Toronto, Ontario, unless the law gives you the right to bring a claim elsewhere.",
    ]],
    ["Changes", [
      "We may update these Terms. If a change is significant we will tell you in the product or by email and, where required, ask you to accept the new version. If you keep using Pathwai after a change takes effect you accept it.",
    ]],
    ["Contact", [`Questions about these Terms: ${LEGAL_EMAIL}.`]],
  ],
};

export const PRIVACY = {
  title: "Privacy Policy",
  intro: `${LEGAL_ENTITY} ("Pathwai", "we", "us") respects your privacy. This policy explains what we collect, why, who sees it and the choices you have. It is written to meet Canadian privacy law (PIPEDA); we treat people elsewhere the same way.\n\nThis is an interim policy for Pathwai's early-testing period. We will replace it with a fuller policy and tell you when we do.`,
  sections: [
    ["What we collect", [
      "Account details: your name, email address and a securely hashed password (or, if you sign in with Google or Apple, the name, email and profile picture they share with us).",
      "Profile details you choose to add: age, what you do, employer or school, city or neighbourhood, bio, skills, interests, goals, photos, phone number and links such as LinkedIn, Instagram or a website. All of this is optional.",
      "Planner answers: what you tell the Pathwai planner so it can match you to programs, such as your startup's stage, what you need, your sector, province or city, team size, whether you are incorporated and your age. Some programs are made for specific groups, so you may also choose to tell us your gender or whether you are a woman, Black, Indigenous or a newcomer founder. These details are sensitive. They are optional, we ask for them only to show you programs you may qualify for, and you will still get results if you leave them blank. We do not sell them, use them for advertising, or send them to the programs: you apply on each program's own site.",
      "Community activity: communities you apply to or join, your answers to application questions, event RSVPs and tickets, messages you send, requests and forms you complete, and notification and communication preferences.",
      "Applications (optional): if you tell us which programs you applied to, we keep that on your account. We never ask how it went.",
      "Payments: if you pay dues or buy a ticket, Stripe collects your card details; we receive only a confirmation, the amount and a reference. We never see or store your full card number.",
      "Technical data: IP address, device and browser type, and basic logs we need to keep the service secure and working.",
      "Consent record: when you created your account and which version of these documents you accepted.",
    ]],
    ["How we use it", [
      "To create and secure your account; to let you discover, apply to and take part in communities; to show your profile to others as described below; to deliver messages, event updates and the notifications you've asked for; to process payments through the community's payment account; to prevent abuse and fraud; to fix problems and improve Pathwai; and to meet legal obligations.",
      "We don't sell your personal information and we don't use it for third-party advertising.",
    ]],
    ["Who can see what", [
      "People in the communities you belong to, and other Pathwai members, may see the profile details you make visible. Your email and phone number follow your visibility setting for each community. You can edit your profile and photos, and change what is shown, in your account at any time.",
      "Community admins can see your application answers and the profile details you share with their community, can message you, and may email or text you through Pathwai if you've opted in. Replying STOP to a text turns texts off. They are responsible for how they use that information; please read a community's own rules before you join.",
      "Which programs you applied to stays private to you unless you choose to count your progress in your communities' totals. If you do, a community only sees totals added up across at least 5 people who chose to share: never your name, your startup or which programs. You can turn this off at any time on your Journey page.",
      "Messages are visible to the people in the conversation, and to us only when needed to investigate abuse, a report you make, or a legal requirement.",
    ]],
    ["Service providers", [
      "We use trusted providers to run Pathwai: cloud hosting and database services, email delivery (SendGrid), text messaging (Twilio), sign-in (Google, Apple) and payments (Stripe). Community admins may also connect tools such as Stripe, Instagram or TikTok, which then receive the information needed for that purpose. These providers may only use your information to provide their service to us or to the community.",
      "We may also disclose information if the law requires it, to protect people's safety or our rights, or in connection with a business transfer (with the same protections).",
    ]],
    ["Where it is stored", [
      "Your information may be stored and processed on servers in Canada, the United States or other countries where our providers operate, where it can be subject to those countries' laws.",
    ]],
    ["Cookies", [
      "We use only the cookies the service needs to work: they keep you signed in and remember which community you are viewing. We don't use advertising or cross-site tracking cookies.",
      "To see how many people use Pathwai, we count page views. This uses no cookie and no name: we record the page, the website or link a visit came from, your time zone (to show roughly which country and city visitors are in), your language, the kind of device, system and browser you use, and a code that changes every day and cannot be traced back to you. We do not keep your IP address. We skip it if your browser sends Do Not Track. Once you have an account, we also keep the date you last used it, so we can see how many people are active.",
      "To understand how people use Pathwai and improve it, we also use PostHog, a product analytics service. It records which links and buttons are clicked and which screens are opened, and key moments such as signing up or saving a profile. It never records what you type, and it can record short screen recordings of how the site is used, in which everything you type and the text of your profile, settings, journey and guide chat are hidden. Once you have an account the activity is tied to an anonymous account number, not your name or email. It keeps a random identifier in your browser's local storage (not a cookie) and receives the address of the page without anything after the question mark. We do not use it on the admin pages, and we skip it if your browser sends Do Not Track.",
    ]],
    ["How long we keep it", [
      "We keep your account information while your account is open. You can delete your account yourself in Settings, or write to us. We delete or anonymize your personal information within 30 days, except where we must keep some records for legal, security or payment reasons. Backups may hold a copy until they are overwritten in the normal cycle. Content you posted in a community (such as event comments or messages other people received) may remain visible to them in anonymized form.",
    ]],
    ["Your choices and rights", [
      "You can access and correct your information in your account, opt out of text and email messages in Settings (and reply STOP to any text), and ask us to delete your account. You can also ask for a copy of your information, withdraw consent, or raise a privacy concern with us at the address below. You may also complain to the Office of the Privacy Commissioner of Canada.",
    ]],
    ["Security", [
      "We use industry-standard safeguards, including encrypted connections, hashed passwords and encrypted storage of integration keys, and limit who can access personal information. No system is perfectly secure, so please use a strong, unique password.",
    ]],
    ["If something goes wrong", [
      "If a security incident puts your information at real risk of serious harm, we will tell you directly, as soon as we can, what happened, what information was involved, what we have done and what you can do. We will also report it to the Privacy Commissioner of Canada as the law requires, and we keep a record of every incident.",
    ]],
    ["AI features", [
      "Pathwai's AI guide is available to people with an account. Our own rules first work out the answer from your startup profile and the program catalog: which programs fit you, when they close and what they ask for. We then send your question and those facts to an AI service (OpenAI) so it can put the answer in plain words. We take your startup's name out first, and the service is told to use only the facts we give it and cannot add programs to what we show you. The same happens for the short summary at the top of your plan, which also includes your stage and your goal. You can ask the guide up to 60 questions a day.",
      "To pick resources that fit what your business does, we may send the short description you write about it to an AI service (OpenAI), when you save your startup profile and when your plan is built or refreshed (when you change your profile, and about once a week). That is your one-line description, your goal, and the problem, solution and market parts of your pitch, up to 1,500 characters. When your plan is built we also send your stage, what you need and your province, together with the public details of up to 30 candidate programs, and the service grades how closely each one fits your business. We never send your name, email, location, team size, traction figures, documents, or which programs you track or applied to. The service returns only a short list of topics (for example \"clean energy\") and a grade and one-line reason for each program, which we store on your profile and use to order resources and explain why they fit. Those grades only change the order and the reasons shown: our own rules alone decide whether you are eligible. We do not let the provider use this text to train its models. Editing or removing your description replaces the topics. If this is switched off, your resources are still picked from the keywords in your description, on our servers.",
      "We also use an AI service to read the public web pages of programs, so we can say what each program is for. That reads only public pages and involves no personal information.",
    ]],
    ["Who is responsible for privacy", [
      `Our privacy lead is the Pathwai founder. Reach them at ${LEGAL_EMAIL}.`,
    ]],
    ["Children", [
      "Pathwai is not for children under 13 and we don't knowingly collect their information. If you believe a child under 13 has an account, contact us and we'll remove it.",
    ]],
    ["Changes to this policy", [
      "We'll post updates here and, if the change is significant, tell you in the product or by email.",
    ]],
    ["Contact us", [`Privacy questions, access or deletion requests: ${LEGAL_EMAIL}.`]],
  ],
};
