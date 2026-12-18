import { useMemo, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { StatusCopyProvider } from "@gene-guidelines/ui";
import { uiStatusCopy } from "../utils/statusCopy";

export interface TranslatedStatusCopyProps {
  readonly children: ReactNode;
}

/** Gives every status pill on the site its copy in the page's language (common:uiStatus); a pill with its own label keeps it. */
export function TranslatedStatusCopy({ children }: TranslatedStatusCopyProps) {
  // react-i18next hands out a new `t` when the language changes, so the copy follows the URL's locale.
  const { t } = useTranslation("common");
  const copy = useMemo(() => uiStatusCopy(t), [t]);
  return <StatusCopyProvider copy={copy}>{children}</StatusCopyProvider>;
}
