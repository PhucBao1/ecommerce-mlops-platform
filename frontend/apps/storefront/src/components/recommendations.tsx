import { Suspense } from "react";

import { RecoGrid } from "@/components/reco-grid";
import { getRecommendations, type RecoInput } from "@/lib/recommend";

type Props = { title: string; input: RecoInput };

/** Khối gợi ý, tải riêng để không làm chậm phần còn lại của trang. Không có gì để gợi ý thì không hiện. */
export function Recommendations(props: Props) {
  return (
    <Suspense fallback={null}>
      <Block {...props} />
    </Suspense>
  );
}

async function Block({ title, input }: Props) {
  const reco = await getRecommendations(input);
  if (!reco || reco.items.length === 0) return null;
  const { recommendation_id, slot, model_version, strategy } = reco.meta;
  return (
    <section aria-label={title}>
      <h2 className="mb-3 text-lg font-semibold">{strategy === "trending" ? "Đang được mua nhiều" : title}</h2>
      <RecoGrid key={recommendation_id} meta={{ recommendation_id, slot, model_version }} items={reco.items} />
    </section>
  );
}
