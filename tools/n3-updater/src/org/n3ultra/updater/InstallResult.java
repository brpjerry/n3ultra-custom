package org.n3ultra.updater;

/** Match recovery's journal to the update requested by this app. */
final class InstallResult {
 static String describe(String expected, String result) {
  String[] lines=result.trim().split("\\n");
  boolean valid=lines.length==4&&lines[0].matches("[0-9a-f]{64}")
    &&lines[1].matches("started|system|data|complete")
    &&lines[2].matches("update|first-install|restore")
    &&lines[3].matches("[0-9]+\\.[0-9]+\\.[0-9]+");
  if(!expected.isEmpty()&&(!valid||!expected.equals(lines[0])))
   return "Update did not complete. Select the original update ZIP to retry.";
  if(!valid)return null;
  return lines[1].equals("complete")?"Installed successfully: "+lines[3]
    :"Previous installation stopped at "+lines[1]+". Retry the original ZIP in recovery, or use the restore ZIP to return to stock.";
 }
}
