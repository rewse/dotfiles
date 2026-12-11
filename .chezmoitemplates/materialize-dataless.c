// Runs a command with dataless file materialization turned on.
//
// macOS starts user processes with the process-scope
// IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES policy off, so open() on a File
// Provider placeholder (an OneDrive file that is not cached locally) fails with
// EDEADLK instead of downloading it. The policy survives exec and is inherited
// by children, so turning it on here covers the whole process tree below the
// command.
//
// Usage:
//   materialize-dataless -q                Exit 0 if the policy is already on.
//   materialize-dataless COMMAND [ARG...]  Turn the policy on and exec COMMAND.

#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>

static int Usage(void) {
  fputs("usage: materialize-dataless -q\n"
        "       materialize-dataless COMMAND [ARG...]\n",
        stderr);
  return 2;
}

int main(int argc, char *argv[]) {
  if (argc < 2) {
    return Usage();
  }

  if (strcmp(argv[1], "-q") == 0) {
    if (argc != 2) {
      return Usage();
    }
    int policy = getiopolicy_np(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES,
                                IOPOL_SCOPE_PROCESS);
    return policy == IOPOL_MATERIALIZE_DATALESS_FILES_ON ? 0 : 1;
  }

  if (setiopolicy_np(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES,
                     IOPOL_SCOPE_PROCESS,
                     IOPOL_MATERIALIZE_DATALESS_FILES_ON) != 0) {
    // Still run the command so a shell never fails to start over this.
    fprintf(stderr, "materialize-dataless: setiopolicy_np: %s\n",
            strerror(errno));
  }

  execvp(argv[1], &argv[1]);
  fprintf(stderr, "materialize-dataless: %s: %s\n", argv[1], strerror(errno));
  return 127;
}
