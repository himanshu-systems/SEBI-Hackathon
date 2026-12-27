// Questions to begin with. A test asks each of them, so none leads nowhere.
import type { Where } from "@/lib/ask";

export interface Example { question: string; language?: string; where?: Where }
export const EXAMPLES: { title: string; questions: Example[]; draft?: boolean }[] = [
  { title: "The law", questions: [
    { question: "How much must the promoters keep after the issue?" },
    { question: "Can we use the money to repay a loan from a promoter?" },
    { question: "How long are the promoters' shares locked in?" },
    { question: "How long does an SME IPO take?" },
  ] },
  { title: "What is about to change", questions: [
    { question: "What will change for SME IPOs in 2027?" },
    { question: "Is market making being removed?" },
  ] },
  { title: "Your company", draft: true, questions: [
    { question: "What is our revenue in Fiscal 2025?" },
    { question: "Who is the registrar to our issue?" },
    { question: "Do we have a GST registration?" },
  ] },
  { title: "In your language", questions: [
    { question: "क्या आईपीओ के पैसे से प्रमोटर का कर्ज चुकाया जा सकता है?", language: "hi" },
    { question: "પ્રમોટરના શેર કેટલા સમય માટે લોક-ઇન રહે છે?", language: "gu" },
    { question: "प्रवर्तकांचे शेअर्स किती काळ लॉक-इन असतात?", language: "mr" },
    { question: "எஸ்எம்இ ஐபிஓவுக்கு குறைந்தபட்ச செயல்பாட்டு லாபம் எவ்வளவு?", language: "ta" },
    { question: "এসএমই আইপিও-র জন্য ন্যূনতম পরিচালন মুনাফা কত হতে হবে?", language: "bn" },
    { question: "promoter ke shares kitne saal lock-in rahenge" },
  ] },
];
