export const questionKey = question => question.studyKey || question.id;

export function pendingQuestions(selection, bank, cards) {
  const seen = new Set(bank.filter(question => cards.get(question.id)?.attempts > 0).map(questionKey));
  return selection.filter(question => !seen.has(questionKey(question)));
}

export function questionCoverage(rows, topicFor, sectionFor) {
  const counts = { total: rows.length, pdf: 0, linked: 0, suggested: 0 };
  for (const question of rows) {
    const topic = topicFor(question);
    if (!topic) continue;
    counts.pdf++;
    const section = sectionFor(question, topic);
    if (!section) continue;
    if (question.pdfSection && section.heading === question.pdfSection) counts.linked++;
    else counts.suggested++;
  }
  return counts;
}
