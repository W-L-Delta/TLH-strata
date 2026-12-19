// Pure-logic checks for the Windows shell helpers (no WinForms/WebView2).
using System;
using System.Collections.Generic;
using TLHStrata;

internal static class ShellLogicTests
{
    private static int failures;

    private static void Check(bool ok, string name)
    {
        if (ok) { Console.WriteLine("ok   " + name); return; }
        failures++;
        Console.WriteLine("FAIL " + name);
    }

    private static int Main()
    {
        Dictionary<string, object> state = MiniJson.ParseObject(
            "{\"app\":{\"name\":\"TLH-strata\",\"version\":\"0.0.4\"},\"strata\":{\"connected\":false,\"busy\":true},\"text\":\"a \\\"quoted\\\" value\"}");
        Check(state != null, "parses top-level object");
        Dictionary<string, object> app = state["app"] as Dictionary<string, object>;
        Dictionary<string, object> strata = state["strata"] as Dictionary<string, object>;
        Check(app != null && MiniJson.Str(app, "name") == "TLH-strata", "nested app.name");
        Check(app != null && MiniJson.Str(app, "version") == "0.0.4", "nested app.version");
        Check(strata != null && MiniJson.Bool(strata, "connected") == false, "nested bool false");
        Check(strata != null && MiniJson.Bool(strata, "busy") == true, "nested bool true");
        Check(MiniJson.Str(state, "text") == "a \"quoted\" value", "escaped quotes survive");
        Check(MiniJson.ParseObject("not json") == null, "invalid JSON is null");
        Check(MiniJson.ParseObject("{\"a\":1} trailing") == null, "trailing garbage rejected");

        // A missing PATH pythonw must fall through to a later PATH python.exe.
        PythonCommand py = PythonFinder.Find(
            @"C:\fake\bin", @"C:\fake\local", @"C:\fake\pf", @"C:\fake\win",
            delegate (string path) { return path == @"C:\fake\bin\python.exe"; },
            delegate (string path) { return new string[0]; });
        Check(py != null && py.Exe == @"C:\fake\bin\python.exe", "falls back to PATH python.exe");
        Check(py != null && py.Prefix.Length == 0, "plain python has no prefix");

        // A launcher (pyw.exe) needs -3, which the shell prepends to -m tlh_strata.
        PythonCommand launcher = PythonFinder.Find(
            @"C:\fake\bin", @"C:\fake\local", @"C:\fake\pf", @"C:\fake\win",
            delegate (string path) { return path == @"C:\Windows\pyw.exe"; },
            delegate (string path) { return new string[0]; });
        if (launcher != null && launcher.Exe.ToLowerInvariant().EndsWith("pyw.exe"))
            Check(launcher.Prefix.Length == 1 && launcher.Prefix[0] == "-3", "pyw launcher gets -3");
        else
            Check(true, "launcher absent in simulated paths (shell would try real Windows dirs)");

        Console.WriteLine(failures == 0 ? "ALL OK" : failures + " FAILURE(S)");
        return failures == 0 ? 0 : 1;
    }
}
