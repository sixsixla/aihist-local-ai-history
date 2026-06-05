# Project_J Example

Target:

```text
D:\P4Workspace\client\mainline\game_client\Project_J
```

Enable AIHist:

```bat
aihist auto on --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Start a session:

```bat
aihist begin "change billboard logic" --path D:\P4Workspace\client\mainline\game_client\Project_J --agent codex
```

Mark a file before editing:

```bat
aihist mark Assets\Script\Game\Client\ClientLogicEntity\Components\Role\Billboard\BillBoardComponent.cs --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Save a stage:

```bat
aihist save "update billboard behavior" --path D:\P4Workspace\client\mainline\game_client\Project_J
```

List history:

```bat
aihist list --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Diff a checkpoint:

```bat
aihist diff <checkpoint-id> --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Preview rollback:

```bat
aihist rollback --path D:\P4Workspace\client\mainline\game_client\Project_J
```

End:

```bat
aihist end "finish and verify" --path D:\P4Workspace\client\mainline\game_client\Project_J
```
