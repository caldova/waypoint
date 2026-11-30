/**
 * Keeps model names and candidate ids (gpt-6-astra, mai-…, candidate_14) on
 * one line. Chinese text can break anywhere, including inside "gpt-5.5",
 * which then reads as two separate things.
 */
const UNBREAKABLE = /((?:gpt|mai|o\d)-[\w.-]*\w|candidate_\d+)/gi;

export function KeepIds({ text }: { text: string }) {
  return (
    <>
      {text.split(UNBREAKABLE).map((part, index) =>
        index % 2 === 1 ? (
          <span key={index} className="whitespace-nowrap">
            {part}
          </span>
        ) : (
          part
        ),
      )}
    </>
  );
}
