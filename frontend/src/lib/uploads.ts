export function validateFile(
  file: File,
  limit = 20,
  extensions = [".log", ".txt", ".md", ".json", ".csv", ".pdf"],
) {
  if (
    !extensions.some((extension) =>
      file.name.toLowerCase().endsWith(extension.toLowerCase()),
    )
  )
    return "Unsupported file type.";
  if (file.size > limit * 1024 * 1024) return `File exceeds ${limit} MB.`;
  if (file.size === 0) return "File is empty.";
  return undefined;
}
