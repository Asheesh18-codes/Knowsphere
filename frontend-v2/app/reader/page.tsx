import { Suspense } from "react";

import { Reader } from "../../features/reader/reader";

export default function ReaderPage() {
  return (
    <Suspense fallback={<p>Loading reader...</p>}>
      <Reader />
    </Suspense>
  );
}