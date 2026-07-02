#### **Query and Mutation**

GraphQL provides two ways than you can interact with your data. Query is used to read or fetch data from the server. Mutation is used to modify or post data to the server.

#### **Fetch the devices**

This query will list all the devices available in your account. You can specify what fields you are interested and get it returned from the result.

```
query{  
  devices (query : {}) {  
    page{  
      edges{  
        cursor,  
        node{  
          _id,  
          deviceName,  
          UUID,  
          pairingCode,  
          currentType,  
          currentAssetId,  
          currentPlaylistId,  
          localAppVersion,  
        }  
      }  
    }  
  }  
}
```

![](https://support.optisigns.com/hc/article_attachments/36565329200147)

#### **Fetch a specific asset**

If you want to fetch the data following a condition, you can do so by supply an argument. This query will get the asset named "Houston Weather Test" in your account.

```
query{  
  assets (query : {originalFileName:"Houston Weather Test"}) {  
    page{  
      edges{  
        cursor,  
        node{  
          _id,  
          appType,  
          fileType,  
          name,  
          filename  
        }  
      }  
    }  
  }  
}
```

![](https://support.optisigns.com/hc/article_attachments/36565329203091)

**Previous Article - [Generate and Manage API Key](https://support.optisigns.com/hc/en-us/articles/4414563797139-Generate-Manage-OptiSigns-API-Key)**

**Next Article - [GraphQL API Tutorial: Pair and Assign Content to Screen](https://support.optisigns.com/hc/en-us/articles/4414553099667-GraphQL-API-Tutorial-Pair-and-Assign-Content-to-Screen)**