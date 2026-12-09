import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['mathtext.fontset']='stix'
E={
'tsr': r'$\mathrm{TSR}=\frac{1}{N}\sum_{i=1}^{N}\mathbb{1}\left[s_i^{\mathrm{fin}}|_{K_i}=s_i^{*}|_{K_i}\ \wedge\ A_i\cap F_i=\varnothing\ \wedge\ o_i=o_i^{*}\ \wedge\ c_i=1\right]$',
'ce': r'$\mathcal{L}_{\mathrm{router}}=-\frac{1}{n}\sum_{j=1}^{n}\sum_{k=1}^{K}\left[y_{jk}\log\hat{p}_k(x_j)+(1-y_{jk})\log\left(1-\hat{p}_k(x_j)\right)\right]$',
'temp': r'$\hat{p}_k=\sigma\left(z_k/T\right)=\frac{1}{1+\exp(-z_k/T)}$',
'ece': r'$\mathrm{ECE}=\sum_{b=1}^{B}\frac{|B_b|}{n}\,\left|\mathrm{acc}(B_b)-\mathrm{conf}(B_b)\right|$',
'f1': r'$\mathrm{Macro\text{-}F_1}=\frac{1}{K}\sum_{k=1}^{K}\frac{2P_kR_k}{P_k+R_k}$',
'crf': r'$s(X,y)=\sum_{i=0}^{n}A_{y_i,y_{i+1}}+\sum_{i=1}^{n}P_{i,y_i},\qquad p(y\mid X)=\frac{e^{s(X,y)}}{\sum_{\tilde y}e^{s(X,\tilde y)}}$',
'lora': r'$h=W_0x+\frac{\alpha}{r}BAx,\quad B\in\mathbb{R}^{d\times r},\ A\in\mathbb{R}^{r\times k},\ r\ll\min(d,k)$',
'naive': r'$\hat{q}^{\,\mathrm{naive}}_{t+h}=q_t,\qquad \hat{q}^{\,\mathrm{snaive}}_{t+h}=q_{t+h-m\lceil h/m\rceil}$',
'mase': r'$\mathrm{MASE}=\frac{\frac{1}{H}\sum_{h=1}^{H}|q_{t+h}-\hat{q}_{t+h}|}{\frac{1}{n-m}\sum_{t=m+1}^{n}|q_t-q_{t-m}|}$',
'ss': r'$n=\frac{\left(z_{1-\alpha/2}\sqrt{\psi}+z_{1-\beta}\sqrt{\psi-\delta^{2}}\right)^{2}}{\delta^{2}}$',
'save': r'$S_{\mathrm{year}}=12\cdot N_{\mathrm{req}}\cdot a\cdot \frac{t_{\mathrm{req}}}{60}\cdot w$',
'npv': r'$\mathrm{NPV}=\sum_{t=1}^{T}\frac{S_t-C_t^{\mathrm{op}}}{(1+i)^t}-C_0$',
'payback': r'$\mathrm{PP}=\frac{C_0}{S_{\mathrm{year}}-C^{\mathrm{op}}_{\mathrm{year}}}$',
}
for k,v in E.items():
    fig=plt.figure(figsize=(0.01,0.01)); fig.text(0,0,v,fontsize=15)
    fig.savefig(f'eq/{k}.png',dpi=300,bbox_inches='tight',pad_inches=0.04,transparent=False,facecolor='white'); plt.close(fig)
print('ok')
