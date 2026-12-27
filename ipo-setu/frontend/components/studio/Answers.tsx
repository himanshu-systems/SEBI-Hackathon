"use client";
/* What a check asks for, and the fields where it is answered, right below the question. */
import React, { useMemo, useState } from "react";
import { useIssuer } from "@/lib/draft";
import { openable } from "@/lib/model";
import { Fields } from "./form";
import { OnAnotherScreen } from "./Step";

/** The fields a question names. They are chosen once, when the question is opened: answering it must not make the
 *  field go away under the cursor. */
export function AnswerHere({ schema, paths }: { schema: any; paths: string[] }) {
  const issuer = useIssuer((d) => d);
  const [first] = useState(issuer);
  const key = paths.join("\n");
  const at = useMemo(() => openable(schema, first, key ? key.split("\n") : []), [schema, first, key]);
  return (
    <>
      {at.open.length > 0 && <Fields paths={at.open} />}
      {at.elsewhere.map((e) => <OnAnotherScreen key={e} at={e} />)}
    </>
  );
}
