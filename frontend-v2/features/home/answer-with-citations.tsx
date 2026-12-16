import Link from "next/link";

import { citationHref } from "../../lib/citation-link";
import type { Source } from "./home-controller";

type Props = {
  answer: string;
  sources: Source[];
};

export function AnswerWithCitations({ answer, sources }: Props) {
  const parts = answer.split(
    /(\[\s*S\d+(?:\s*,\s*S\d+)*\s*\])/g,
  );

  return (
    <>
      {parts.map((part, index) => {
        const isCitation = /^\[\s*S\d+(?:\s*,\s*S\d+)*\s*\]$/.test(
          part,
        );

        if (!isCitation) {
          return <span key={index}>{part}</span>;
        }

        const labels = part
          .slice(1, -1)
          .split(",")
          .map((label) => label.trim());

        return (
          <span key={index}>
            [
            {labels.map((label, labelIndex) => {
              const source = sources.find((item) => item.label === label);
              const href = source ? citationHref(source) : null;

              return (
                <span key={`${label}-${labelIndex}`}>
                  {labelIndex > 0 && ", "}
                  {href ? <Link href={href}>{label}</Link> : label}
                </span>
              );
            })}
            ]
          </span>
        );
      })}
    </>
  );
}